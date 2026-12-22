# SPDX-License-Identifier: AGPL-3.0-or-later
"""What deleting transactions does to every row that points at one.

Covers: KAL-TXN-028, KAL-TXN-029

A single delete and the delete of a selection are one method
(``TransactionService.delete_many``), so they agree on all of it.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kaleta.db.base import Base
from kaleta.exceptions import NotFoundError
from kaleta.models.account import Account, AccountType
from kaleta.models.audit_log import AuditLog
from kaleta.models.category import Category, CategoryType
from kaleta.models.dismissed_transfer_pair import DismissedTransferPair
from kaleta.models.holding import Holding, HoldingPurchase, InstrumentKind
from kaleta.models.personal_loan import (
    Counterparty,
    LoanDirection,
    PersonalLoan,
    PersonalLoanRepayment,
)
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.tag import Tag, transaction_tags
from kaleta.models.transaction import (
    Transaction,
    TransactionSplit,
    TransactionType,
    TransferDirection,
)
from kaleta.services import TransactionService

DAY = datetime.date(2026, 11, 5)


async def _add(session: AsyncSession, row: Any) -> int:
    session.add(row)
    await session.commit()
    return int(row.id)


async def _account(session: AsyncSession, name: str = "mKonto") -> int:
    return await _add(session, Account(name=name, type=AccountType.CHECKING, currency="PLN"))


async def _tx(session: AsyncSession, account_id: int, **changes: Any) -> int:
    fields: dict[str, Any] = {
        "type": TransactionType.EXPENSE,
        "amount": Decimal("200.00"),
        "date": DAY,
        "description": "Na wakacje",
    }
    return await _add(session, Transaction(account_id=account_id, **{**fields, **changes}))


async def _transfer(session: AsyncSession) -> tuple[int, int]:
    mkonto, savings = await _account(session), await _account(session, "Oszczędności")
    leg = {"type": TransactionType.TRANSFER, "is_internal_transfer": True}
    out_id = await _tx(session, mkonto, transfer_direction=TransferDirection.OUT, **leg)
    in_id = await _tx(session, savings, transfer_direction=TransferDirection.IN, **leg)
    for one, other in ((out_id, in_id), (in_id, out_id)):
        row = await session.get(Transaction, one)
        assert row is not None
        row.linked_transaction_id = other
    await session.commit()
    return out_id, in_id


async def _ids(session: AsyncSession, model: Any) -> list[int]:
    session.expire_all()
    return list((await session.execute(select(model.id).order_by(model.id))).scalars())


def _names(table: str) -> set[tuple[str, str]]:
    """Every (table, column) whose foreign key points at ``table``."""
    return {
        (other.name, column.name)
        for other in Base.metadata.tables.values()
        for column in other.columns
        for key in column.foreign_keys
        if key.column.table.name == table
    }


def test_every_reference_is_known() -> None:
    """Covers: KAL-TXN-028

    A new table that points at a transaction has to say what a delete does with it:
    a test here, then this list.
    """
    assert _names("transactions") == {
        ("dismissed_transfer_pairs", "first_transaction_id"),  # goes with the row
        ("dismissed_transfer_pairs", "second_transaction_id"),  # goes with the row
        ("holding_purchases", "transaction_id"),  # stays, without the link
        ("personal_loan_repayments", "linked_transaction_id"),  # stays, without the link
        ("personal_loans", "transaction_id"),  # stays, without the link
        ("transaction_splits", "transaction_id"),  # goes with the row
        ("transaction_tags", "transaction_id"),  # goes with the row; the tag stays
        ("transactions", "linked_transaction_id"),  # the other side goes too
    }


async def test_lines_tags_and_dismissed_pairs_go_with_the_row(session: AsyncSession) -> None:
    """Covers: KAL-TXN-028"""
    account = await _account(session)
    food = await _add(session, Category(name="Spożywcze", type=CategoryType.EXPENSE))
    tag = await _add(session, Tag(name="wakacje"))
    split = await _tx(session, account, is_split=True)
    await _add(session, TransactionSplit(transaction_id=split, category_id=food, amount=1))
    tagged_id = await _tx(session, account)
    await session.execute(insert(transaction_tags).values(transaction_id=tagged_id, tag_id=tag))
    await session.commit()
    savings = await _account(session, "Oszczędności")
    income = await _tx(session, savings, type=TransactionType.INCOME)
    await _add(
        session, DismissedTransferPair(first_transaction_id=tagged_id, second_transaction_id=income)
    )

    deleted = await TransactionService(session).delete_many([split, tagged_id])

    assert deleted == [split, tagged_id]
    assert await _ids(session, Transaction) == [income]
    assert await _ids(session, TransactionSplit) == []
    assert await _ids(session, DismissedTransferPair) == []
    assert (await session.execute(select(transaction_tags))).all() == []
    assert await _ids(session, Tag) == [tag]


async def test_a_loan_and_a_purchase_stay_without_the_link(session: AsyncSession) -> None:
    """Covers: KAL-TXN-028 — the loan and the holding are still owed and owned."""
    account = await _account(session)
    lent, repaid, bought = [await _tx(session, account) for _ in range(3)]
    loan = await _add(
        session,
        PersonalLoan(
            counterparty_id=await _add(session, Counterparty(name="Anna")),
            direction=LoanDirection.OUTGOING,
            principal=Decimal("200.00"),
            currency="PLN",
            opened_at=DAY,
            transaction_id=lent,
        ),
    )
    repayment = await _add(
        session,
        PersonalLoanRepayment(
            loan_id=loan, amount=Decimal("200.00"), date=DAY, linked_transaction_id=repaid
        ),
    )
    holding = await _add(session, Holding(name="ETF", kind=InstrumentKind.FUND, currency="PLN"))
    purchase = await _add(
        session,
        HoldingPurchase(
            holding_id=holding,
            purchased_on=DAY,
            units=Decimal("1"),
            unit_price=Decimal("200"),
            transaction_id=bought,
        ),
    )

    await TransactionService(session).delete_many([lent, repaid, bought])

    session.expire_all()
    kept_loan = await session.get(PersonalLoan, loan)
    kept_repayment = await session.get(PersonalLoanRepayment, repayment)
    kept_purchase = await session.get(HoldingPurchase, purchase)
    assert kept_loan is not None and kept_loan.transaction_id is None
    assert kept_repayment is not None and kept_repayment.linked_transaction_id is None
    assert kept_purchase is not None and kept_purchase.transaction_id is None


async def test_a_posted_plan_is_due_again(session: AsyncSession) -> None:
    """Covers: KAL-TXN-028 — the plan stays; only its payment is gone."""
    account = await _account(session)
    plan = await _add(
        session,
        PlannedTransaction(
            name="Czynsz",
            amount=Decimal("200.00"),
            type=TransactionType.EXPENSE,
            account_id=account,
            frequency=RecurrenceFrequency.MONTHLY,
            start_date=DAY,
        ),
    )
    posted = await _tx(session, account, planned_transaction_id=plan)

    await TransactionService(session).delete_many([posted])

    assert await _ids(session, PlannedTransaction) == [plan]


@pytest.mark.parametrize("named", ["outgoing", "incoming", "both"])
async def test_one_side_takes_the_other_along(session: AsyncSession, named: str) -> None:
    """Covers: KAL-TXN-029"""
    out_id, in_id = await _transfer(session)
    ids = {"outgoing": [out_id], "incoming": [in_id], "both": [in_id, out_id]}[named]

    deleted = await TransactionService(session).delete_many(ids)

    assert deleted == [out_id, in_id]
    assert await _ids(session, Transaction) == []


async def test_both_sides_go_in_a_session_that_does_not_autoflush(db_engine: Any) -> None:
    """Covers: KAL-TXN-029 — the pages' sessions do not autoflush; there the flush
    loaded each side's link and found a circle when both went in one flush."""
    factory = async_sessionmaker(
        db_engine, expire_on_commit=False, autoflush=False, join_transaction_mode="create_savepoint"
    )
    async with factory() as session:
        out_id, in_id = await _transfer(session)
    async with factory() as session:
        deleted = await TransactionService(session).delete_many([in_id])
        assert deleted == [out_id, in_id]
        assert await _ids(session, Transaction) == []


async def test_a_single_delete_takes_the_other_side_along(session: AsyncSession) -> None:
    """Covers: KAL-TXN-029"""
    out_id, _in_id = await _transfer(session)

    assert await TransactionService(session).delete(out_id) is True

    assert await _ids(session, Transaction) == []


async def test_a_row_that_is_gone_deletes_nothing(session: AsyncSession) -> None:
    """Covers: KAL-TXN-028"""
    account = await _account(session)
    kept = await _tx(session, account)

    with pytest.raises(NotFoundError) as refused:
        await TransactionService(session).delete_many([kept, kept + 1000])

    assert refused.value.message_key == "errors.transaction.rows_gone"
    await session.rollback()
    assert await _ids(session, Transaction) == [kept]


async def test_a_failure_half_way_deletes_nothing(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-TXN-028 — one transaction: the first delete is undone with the rest."""
    account = await _account(session)
    ids = [await _tx(session, account) for _ in range(3)]
    real_delete = session.delete
    calls = 0

    async def fail_second(row: object) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("the database went away")
        await real_delete(row)

    monkeypatch.setattr(session, "delete", fail_second)
    with pytest.raises(RuntimeError):
        await TransactionService(session).delete_many(ids)
    monkeypatch.undo()

    await session.rollback()
    assert await _ids(session, Transaction) == ids


async def test_every_deleted_row_is_in_the_audit_log(session: AsyncSession) -> None:
    """Covers: KAL-TXN-028 — deleted through the ORM, so the audit sees each row."""
    out_id, in_id = await _transfer(session)

    await TransactionService(session).delete_many([out_id])

    logged = await session.execute(
        select(AuditLog.record_id).where(
            AuditLog.table_name == "transactions",
            AuditLog.operation == "DELETE",
            # The suite shares one family: other tests leave deletions of their own.
            AuditLog.record_id.in_([out_id, in_id]),
        )
    )
    assert sorted(logged.scalars()) == [out_id, in_id]
