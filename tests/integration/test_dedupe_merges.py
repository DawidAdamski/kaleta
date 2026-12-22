# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a merge of duplicates keeps, what it refuses, and that it never deletes more.

Covers: KAL-DUP-005, KAL-DUP-006, KAL-DUP-007, KAL-DUP-008, KAL-DUP-009,
KAL-DUP-011

The links to funds, plans, gifts and holdings are in ``test_dedupe_merge_links.py``.
"""

from __future__ import annotations

import asyncio
import datetime
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import Table, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from kaleta.db.base import Base
from kaleta.exceptions import ConflictError, KaletaError, NotFoundError, ValidationError
from kaleta.models.account import Account, AccountType
from kaleta.models.budget import Budget
from kaleta.models.categorisation_rule import CategorisationRule
from kaleta.models.category import Category, CategoryType
from kaleta.models.dismissed_transfer_pair import DismissedTransferPair
from kaleta.models.gift import GiftCell, GiftOccasion, GiftPerson
from kaleta.models.holding import Holding, HoldingPurchase, InstrumentKind
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.payee import Payee
from kaleta.models.personal_loan import (
    Counterparty,
    LoanDirection,
    PersonalLoan,
    PersonalLoanRepayment,
)
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.report import SavedReport
from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind
from kaleta.models.subscription import Subscription
from kaleta.models.tag import Tag, transaction_tags
from kaleta.models.transaction import (
    Transaction,
    TransactionSplit,
    TransactionType,
    TransferDirection,
)
from kaleta.schemas.yearly_plan import FixedLine, VariableLine, YearlyPlanPayload
from kaleta.services import AccountService, DedupeService, PayeeService
from kaleta.services.yearly_plan_service import YearlyPlanService
from tests.conftest import _POSTGRES_URL, SUITE_FAMILY

DAY = datetime.date(2026, 4, 10)


async def _add(session: AsyncSession, row: Any) -> int:
    session.add(row)
    await session.commit()
    return int(row.id)


async def _account(session: AsyncSession, name: str = "Konto") -> int:
    return await _add(session, Account(name=name, type=AccountType.CHECKING, currency="PLN"))


async def _tx(session: AsyncSession, account_id: int, **changes: Any) -> int:
    fields: dict[str, Any] = {
        "type": TransactionType.EXPENSE,
        "amount": Decimal("50.00"),
        "date": DAY,
        "description": "PASIBUS",
    }
    return await _add(session, Transaction(account_id=account_id, **{**fields, **changes}))


async def _leg(session: AsyncSession, account_id: int, direction: TransferDirection) -> int:
    return await _tx(
        session,
        account_id,
        type=TransactionType.TRANSFER,
        transfer_direction=direction,
        is_internal_transfer=True,
    )


async def _link(session: AsyncSession, first: int, second: int) -> None:
    for one, other in ((first, second), (second, first)):
        row = await session.get(Transaction, one)
        assert row is not None
        row.linked_transaction_id = other
    await session.commit()


async def _category(session: AsyncSession, name: str, **changes: Any) -> int:
    fields = {"type": CategoryType.EXPENSE, **changes}
    return await _add(session, Category(name=name, **fields))


async def _merge_transactions(session: AsyncSession, keep: int, *others: int) -> int:
    try:
        return await DedupeService(session).merge_transactions(
            keeper_id=keep, other_ids=list(others)
        )
    finally:
        await session.rollback()
        session.expire_all()


async def _merge_categories(session: AsyncSession, keep: int, *others: int) -> int:
    try:
        return await DedupeService(session).merge_categories(keeper_id=keep, other_ids=list(others))
    finally:
        await session.rollback()
        session.expire_all()


async def _rows(session: AsyncSession, table: str) -> list[tuple[Any, ...]]:
    found = Base.metadata.tables[table]
    result = await session.execute(select(found).order_by(*found.primary_key.columns))
    return [tuple(row) for row in result.all()]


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
    """Covers: KAL-DUP-006, KAL-DUP-007

    A new table that points at a transaction or a category has to say what a
    merge does with it: add it to the merge, to a test here, and then to this list.
    """
    assert _names("transactions") == {
        ("dismissed_transfer_pairs", "first_transaction_id"),
        ("dismissed_transfer_pairs", "second_transaction_id"),
        ("holding_purchases", "transaction_id"),
        ("personal_loan_repayments", "linked_transaction_id"),
        ("personal_loans", "transaction_id"),
        ("transaction_splits", "transaction_id"),
        ("transaction_tags", "transaction_id"),
        ("transactions", "linked_transaction_id"),
    }
    assert _names("categories") == {
        ("budgets", "category_id"),
        ("categories", "parent_id"),
        ("categorisation_rules", "category_id"),
        ("irregular_items", "category_id"),
        ("planned_transactions", "category_id"),
        ("reserve_funds", "backing_category_id"),
        ("subscriptions", "category_id"),
        ("transaction_splits", "category_id"),
        ("transactions", "category_id"),
    }


# ── Finding duplicate transactions ───────────────────────────────────────────


async def test_money_in_and_money_out_are_no_duplicates(session: AsyncSession) -> None:
    """Covers: KAL-DUP-005 — the amount has no sign, so the two look the same."""
    account = await _account(session)
    await _tx(session, account, description="")
    await _tx(session, account, description="", type=TransactionType.INCOME)
    for direction in TransferDirection:
        await _tx(
            session,
            account,
            description="",
            type=TransactionType.TRANSFER,
            transfer_direction=direction,
        )
    assert await DedupeService(session).duplicate_transactions(today=DAY) == []


async def test_a_row_without_a_description_joins_no_two_shops(session: AsyncSession) -> None:
    """Covers: KAL-DUP-012"""
    account = await _account(session)
    ids = [await _tx(session, account, description=text) for text in ("", "BIEDRONKA", "LIDL")]
    for text in ("Zakup kartą BIEDRONKA", "Zakup kartą ORLEN"):
        await _tx(session, account, amount=Decimal("20.00"), description=text)
    listed = await DedupeService(session).duplicate_transactions(today=DAY)
    assert [[item.id for item in group.items] for group in listed] == [ids[:2]]


# ── Merging transactions ─────────────────────────────────────────────────────


async def test_a_transfer_leg_keeps_its_other_side(session: AsyncSession) -> None:
    """Covers: KAL-DUP-005 — an import brought the outgoing side a second time."""
    checking, savings = await _account(session), await _account(session, "Oszczędności")
    imported = await _tx(
        session,
        checking,
        type=TransactionType.TRANSFER,
        transfer_direction=TransferDirection.OUT,
    )
    outgoing = await _leg(session, checking, TransferDirection.OUT)
    incoming = await _leg(session, savings, TransferDirection.IN)
    await _link(session, outgoing, incoming)

    assert await _merge_transactions(session, imported, outgoing) == 1

    kept, other = await session.get(Transaction, imported), await session.get(Transaction, incoming)
    assert kept is not None
    assert other is not None
    assert (kept.linked_transaction_id, kept.is_internal_transfer) == (incoming, True)
    assert other.linked_transaction_id == imported
    assert await AccountService(session).balances() == {
        checking: Decimal("-50.00"),
        savings: Decimal("50.00"),
    }


async def test_the_rate_goes_with_the_other_side(session: AsyncSession) -> None:
    """Covers: KAL-DUP-005 — 50.00 left in one currency and 12.50 arrived in another."""
    checking, euros = await _account(session), await _account(session, "Euro")
    leg = {
        "type": TransactionType.TRANSFER,
        "transfer_direction": TransferDirection.OUT,
    }
    imported = await _tx(session, checking, **leg)
    outgoing = await _tx(
        session, checking, is_internal_transfer=True, exchange_rate=Decimal("0.25"), **leg
    )
    await _link(session, outgoing, await _leg(session, euros, TransferDirection.IN))

    await _merge_transactions(session, imported, outgoing)

    kept = await session.get(Transaction, imported)
    assert kept is not None
    assert kept.exchange_rate == Decimal("0.25")


async def test_two_transfers_are_not_merged_by_one_side(session: AsyncSession) -> None:
    """Covers: KAL-DUP-005 — the other account would keep a side without a partner."""
    checking, savings = await _account(session), await _account(session, "Oszczędności")
    outgoing = []
    for _ in range(2):
        outgoing.append(await _leg(session, checking, TransferDirection.OUT))
        await _link(session, outgoing[-1], await _leg(session, savings, TransferDirection.IN))
    before = await _rows(session, "transactions")

    with pytest.raises(ConflictError) as refused:
        await _merge_transactions(session, *outgoing)

    assert refused.value.message_key == "errors.housekeeping.two_transfers"
    assert await _rows(session, "transactions") == before


async def _gift(session: AsyncSession, person: str) -> int:
    row, occasion = GiftPerson(name=person), GiftOccasion(name="Urodziny")
    session.add_all([row, occasion])
    await session.flush()
    return await _add(
        session,
        GiftCell(year=2026, person_id=row.id, occasion_id=occasion.id, amount=Decimal("50")),
    )


async def _links_of_one_kind(session: AsyncSession, kind: str, rows: list[int]) -> None:
    """Give each of two rows a link of ``kind`` of its own."""
    account = await _account(session, "Inne")
    kept = [await session.get(Transaction, row) for row in rows]
    for name, row_id, row in zip(("Anna", "Ola"), rows, kept, strict=True):
        assert row is not None
        if kind == "gift":
            row.gift_id = await _gift(session, name)
        elif kind == "fund item":
            fund = await _add(
                session,
                ReserveFund(name=name, kind=ReserveFundKind.IRREGULAR, target_amount=Decimal("1")),
            )
            item = IrregularItem(fund_id=fund, name=name, yearly_amount=Decimal("50"))
            row.irregular_item_id = await _add(session, item)
        elif kind == "plan":
            plan = PlannedTransaction(
                name=name,
                amount=Decimal("50.00"),
                type=TransactionType.EXPENSE,
                account_id=account,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=DAY,
            )
            row.planned_transaction_id = await _add(session, plan)
        elif kind == "purchase":
            holding = Holding(name=name, kind=InstrumentKind.FUND, currency="PLN")
            purchase = HoldingPurchase(
                holding_id=await _add(session, holding),
                purchased_on=DAY,
                units=Decimal("1"),
                unit_price=Decimal("50"),
                transaction_id=row_id,
            )
            await _add(session, purchase)
        else:
            loan = PersonalLoan(
                counterparty_id=await _add(session, Counterparty(name=name)),
                direction=LoanDirection.OUTGOING,
                principal=Decimal("50.00"),
                currency="PLN",
                opened_at=DAY,
                transaction_id=row_id if kind == "loan" or name == "Anna" else None,
            )
            loan_id = await _add(session, loan)
            if loan.transaction_id is None:
                repayment = PersonalLoanRepayment(
                    loan_id=loan_id, amount=Decimal("50"), date=DAY, linked_transaction_id=row_id
                )
                await _add(session, repayment)
    await session.commit()


@pytest.mark.parametrize(
    "kind", ["gift", "fund item", "plan", "purchase", "loan", "loan and repayment"]
)
async def test_two_payments_of_two_things_are_no_duplicates(
    session: AsyncSession, kind: str
) -> None:
    """Covers: KAL-DUP-011 — one of them would lose its payment, and the balance be wrong."""
    account = await _account(session)
    rows = [await _tx(session, account), await _tx(session, account)]
    listed = await DedupeService(session).duplicate_transactions(today=DAY)
    assert [[item.id for item in group.items] for group in listed] == [rows]
    await _links_of_one_kind(session, kind, rows)

    assert await DedupeService(session).duplicate_transactions(today=DAY) == []
    for keep, other in (rows, reversed(rows)):
        with pytest.raises(ConflictError) as refused:
            await _merge_transactions(session, keep, other)
        assert refused.value.message_key == "errors.housekeeping.different_links"
    assert {row[0] for row in await _rows(session, "transactions")} == set(rows)


async def test_two_occurrences_of_one_plan_are_two_payments(session: AsyncSession) -> None:
    """Covers: KAL-DUP-011"""
    account = await _account(session)
    first = await _tx(session, account)
    await _links_of_one_kind(session, "plan", [first, await _tx(session, account)])
    kept = await session.get(Transaction, first)
    assert kept is not None
    late = await _tx(
        session,
        account,
        amount=Decimal("70.00"),
        planned_transaction_id=kept.planned_transaction_id,
        date=DAY + datetime.timedelta(days=1),
    )
    kept.amount = Decimal("70.00")
    await session.commit()
    assert await DedupeService(session).duplicate_transactions(today=DAY) == []
    with pytest.raises(ConflictError):
        await _merge_transactions(session, first, late)


async def test_a_third_row_joins_the_one_it_fits(session: AsyncSession) -> None:
    """Covers: KAL-DUP-011 — the two gifts stay two, and the plain row has a group."""
    account = await _account(session)
    rows = [await _tx(session, account) for _ in range(3)]
    await _links_of_one_kind(session, "gift", rows[:2])
    listed = await DedupeService(session).duplicate_transactions(today=DAY)
    assert [[item.id for item in group.items] for group in listed] == [[rows[0], rows[2]]]
    with pytest.raises(ConflictError):
        await _merge_transactions(session, rows[2], *rows[:2])


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"amount": Decimal("50.01")}, id="amount"),
        pytest.param({"type": TransactionType.INCOME}, id="type"),
        pytest.param({"date": DAY + datetime.timedelta(days=2)}, id="date"),
        pytest.param({"account_id": None}, id="account"),
    ],
)
async def test_rows_that_are_no_duplicates_any_more_stay(
    session: AsyncSession, change: dict[str, Any]
) -> None:
    """Covers: KAL-DUP-009 — somebody changed one while the page was open."""
    account = await _account(session)
    keep, other = await _tx(session, account), await _tx(session, account)
    if "account_id" in change:
        change = {"account_id": await _account(session, "Inne")}
    row = await session.get(Transaction, other)
    assert row is not None
    for field, value in change.items():
        setattr(row, field, value)
    await session.commit()

    with pytest.raises(ConflictError) as refused:
        await _merge_transactions(session, keep, other)

    assert refused.value.message_key == "errors.housekeeping.not_duplicates"
    assert await session.get(Transaction, other) is not None


async def test_a_bare_row_takes_over_what_the_member_added(session: AsyncSession) -> None:
    """Covers: KAL-DUP-006"""
    account = await _account(session)
    food, home = await _category(session, "Jedzenie"), await _category(session, "Dom")
    payee = await _add(session, Payee(name="Pasibus"))
    lunch, work = await _add(session, Tag(name="Obiad")), await _add(session, Tag(name="Praca"))
    keep = await _tx(session, account)
    other = await _tx(session, account, payee_id=payee, notes="Z Anną", is_split=True)
    for category, amount in ((food, "30.00"), (home, "20.00")):
        await _add(
            session,
            TransactionSplit(transaction_id=other, category_id=category, amount=Decimal(amount)),
        )
    await session.execute(
        insert(transaction_tags).values(
            [
                {"transaction_id": keep, "tag_id": lunch},
                {"transaction_id": other, "tag_id": lunch},
                {"transaction_id": other, "tag_id": work},
            ]
        )
    )
    await session.commit()

    assert await _merge_transactions(session, keep, other) == 1

    kept = await session.get(Transaction, keep)
    assert kept is not None
    assert (kept.is_split, kept.category_id) == (True, None)
    assert (kept.payee_id, kept.notes) == (payee, "Z Anną")
    splits = (await session.execute(select(TransactionSplit))).scalars().all()
    assert {(s.transaction_id, s.category_id, s.amount) for s in splits} == {
        (keep, food, Decimal("30.00")),
        (keep, home, Decimal("20.00")),
    }
    assert await _rows(session, "transaction_tags") == [(keep, lunch), (keep, work)]


async def test_what_the_kept_row_has_is_not_replaced(session: AsyncSession) -> None:
    """Covers: KAL-DUP-006"""
    account = await _account(session)
    food, home = await _category(session, "Jedzenie"), await _category(session, "Dom")
    keep = await _tx(session, account, category_id=food, notes="Moja")
    other = await _tx(session, account, notes="Druga", is_split=True)
    await _add(
        session, TransactionSplit(transaction_id=other, category_id=home, amount=Decimal("50"))
    )

    await _merge_transactions(session, keep, other)

    kept = await session.get(Transaction, keep)
    assert kept is not None
    assert (kept.category_id, kept.is_split, kept.notes) == (food, False, "Moja")
    assert await _rows(session, "transaction_splits") == []


async def test_loan_money_stays_loan_money(session: AsyncSession) -> None:
    """Covers: KAL-DUP-006 — without the link the reports would count it as spending."""
    account = await _account(session)
    anna = await _add(session, Counterparty(name="Anna"))
    lent_twice = [await _tx(session, account) for _ in range(2)]
    paid_twice = [await _tx(session, account, type=TransactionType.INCOME) for _ in range(2)]
    loan = await _add(
        session,
        PersonalLoan(
            counterparty_id=anna,
            direction=LoanDirection.OUTGOING,
            principal=Decimal("50.00"),
            currency="PLN",
            opened_at=DAY,
            transaction_id=lent_twice[1],
        ),
    )
    repayment = await _add(
        session,
        PersonalLoanRepayment(
            loan_id=loan, amount=Decimal("50.00"), date=DAY, linked_transaction_id=paid_twice[1]
        ),
    )

    await _merge_transactions(session, *lent_twice)
    await _merge_transactions(session, *paid_twice)

    kept_loan = await session.get(PersonalLoan, loan)
    kept_repayment = await session.get(PersonalLoanRepayment, repayment)
    assert kept_loan is not None
    assert kept_repayment is not None
    assert kept_loan.transaction_id == lent_twice[0]
    assert kept_repayment.linked_transaction_id == paid_twice[0]


async def test_a_dismissed_transfer_stays_dismissed(session: AsyncSession) -> None:
    """Covers: KAL-DUP-006"""
    account, savings = await _account(session), await _account(session, "Oszczędności")
    keep, other = await _tx(session, account), await _tx(session, account)
    income = await _tx(session, savings, type=TransactionType.INCOME)
    await _add(
        session, DismissedTransferPair(first_transaction_id=other, second_transaction_id=income)
    )

    await _merge_transactions(session, keep, other)

    pairs = (await session.execute(select(DismissedTransferPair))).scalars().all()
    assert [(p.first_transaction_id, p.second_transaction_id) for p in pairs] == [(keep, income)]


async def test_a_plan_is_not_posted_twice_on_one_day(session: AsyncSession) -> None:
    """Covers: KAL-DUP-009 — a third row holds the day the kept one would take."""
    account = await _account(session)
    plan = await _add(
        session,
        PlannedTransaction(
            name="Czynsz",
            amount=Decimal("50.00"),
            type=TransactionType.EXPENSE,
            account_id=account,
            frequency=RecurrenceFrequency.WEEKLY,
            start_date=DAY,
        ),
    )
    keep = await _tx(session, account)
    other = await _tx(
        session, account, date=DAY + datetime.timedelta(days=1), planned_transaction_id=plan
    )
    await _tx(session, account, amount=Decimal("70.00"), planned_transaction_id=plan)

    with pytest.raises(ConflictError) as refused:
        await _merge_transactions(session, keep, other)

    assert refused.value.message_key == "errors.housekeeping.plan_day_taken"
    assert await session.get(Transaction, other) is not None


async def test_a_second_click_deletes_nothing_more(session: AsyncSession) -> None:
    """Covers: KAL-DUP-009"""
    account = await _account(session)
    keep, other, third = [await _tx(session, account) for _ in range(3)]
    assert await _merge_transactions(session, keep, other) == 1

    for again in ((keep, other), (other, keep), (keep, third, other)):
        with pytest.raises(NotFoundError):
            await _merge_transactions(session, *again)
    with pytest.raises(ValidationError):
        await _merge_transactions(session, keep, keep, third)

    assert {row[0] for row in await _rows(session, "transactions")} == {keep, third}


@pytest_asyncio.fixture
async def connections() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions on connections of their own, which commit for real."""
    engine = create_async_engine(
        _POSTGRES_URL,
        poolclass=NullPool,
        execution_options={"schema_translate_map": {None: SUITE_FAMILY.schema}},
    )
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _merge_at_once(
    connections: async_sessionmaker[AsyncSession],
    merge: Callable[[AsyncSession, int, int], Awaitable[int]],
    *merges: tuple[int, int],
) -> list[str]:
    """Merges at once, each a kept row and the one it deletes; how each one ended."""
    ready = asyncio.Barrier(len(merges))

    async def _run(keep: int, other: int) -> str:
        async with connections() as own:
            await own.connection()
            await ready.wait()
            try:
                return str(await merge(own, keep, other))
            except KaletaError as exc:
                return type(exc).__name__

    return sorted(await asyncio.gather(*(_run(keep, other) for keep, other in merges)))


async def _merge_both_ways(
    connections: async_sessionmaker[AsyncSession],
    merge: Callable[[AsyncSession, int, int], Awaitable[int]],
    first: int,
    second: int,
) -> list[str]:
    """Two merges at once, each keeping what the other deletes; how each one ended."""
    return await _merge_at_once(connections, merge, (first, second), (second, first))


async def test_two_merges_at_once_leave_one_transaction(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-DUP-009 — without the lock both rows went."""
    async with connections() as setup:
        account = await _account(setup, "Konto wyścigu")
        ids = [await _tx(setup, account), await _tx(setup, account)]
    try:
        ends = await _merge_both_ways(
            connections,
            lambda own, keep, other: DedupeService(own).merge_transactions(
                keeper_id=keep, other_ids=[other]
            ),
            *ids,
        )
        assert ends == ["1", "NotFoundError"]
        async with connections() as after:
            left = await after.execute(select(Transaction.id).where(Transaction.id.in_(ids)))
            assert len(left.all()) == 1
    finally:
        async with connections() as cleanup:
            await cleanup.execute(delete(Transaction).where(Transaction.account_id == account))
            await cleanup.execute(delete(Account).where(Account.id == account))
            await cleanup.commit()


async def test_both_sides_of_a_transfer_are_merged_at_once(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-DUP-009 — each merge needs the other's kept row, and none waits forever."""
    async with connections() as setup:
        out_of = await _account(setup, "Konto wyścigu")
        into = await _account(setup, "Oszczędności wyścigu")
        outgoing = await _leg(setup, out_of, TransferDirection.OUT)
        incoming = await _leg(setup, into, TransferDirection.IN)
        await _link(setup, outgoing, incoming)
        extra = [
            await _leg(setup, out_of, TransferDirection.OUT),
            await _leg(setup, into, TransferDirection.IN),
        ]
    accounts = (out_of, into)
    try:
        ends = await _merge_at_once(
            connections,
            lambda own, keep, other: DedupeService(own).merge_transactions(
                keeper_id=keep, other_ids=[other]
            ),
            (outgoing, extra[0]),
            (incoming, extra[1]),
        )
        assert ends == ["1", "1"]
        async with connections() as after:
            left = await after.execute(
                select(Transaction.id, Transaction.linked_transaction_id)
                .where(Transaction.account_id.in_(accounts))
                .order_by(Transaction.id)
            )
            assert [tuple(row) for row in left] == [(outgoing, incoming), (incoming, outgoing)]
    finally:
        async with connections() as cleanup:
            legs = Transaction.account_id.in_(accounts)
            await cleanup.execute(
                update(Transaction).where(legs).values(linked_transaction_id=None)
            )
            await cleanup.execute(delete(Transaction).where(legs))
            await cleanup.execute(delete(Account).where(Account.id.in_(accounts)))
            await cleanup.commit()


@pytest.mark.parametrize("model", [Category, Payee])
async def test_two_merges_at_once_leave_one_name(
    connections: async_sessionmaker[AsyncSession], model: type[Category] | type[Payee]
) -> None:
    """Covers: KAL-DUP-009, KAL-PAY-007"""
    names = ("Wyścig", "WYŚCIG")
    async with connections() as setup:
        if model is Payee:
            ids = [await _add(setup, Payee(name=name)) for name in names]
        else:
            ids = [await _category(setup, name) for name in names]

    async def _merge(own: AsyncSession, keep: int, other: int) -> int:
        if model is Payee:
            return await PayeeService(own).merge(keep, [other])
        return await DedupeService(own).merge_categories(keeper_id=keep, other_ids=[other])

    try:
        assert await _merge_both_ways(connections, _merge, *ids) == ["1", "NotFoundError"]
        async with connections() as after:
            left = await after.execute(select(model.id).where(model.id.in_(ids)))
            assert len(left.all()) == 1
    finally:
        async with connections() as cleanup:
            await cleanup.execute(delete(model).where(model.id.in_(ids)))
            await cleanup.commit()


async def test_a_merge_that_breaks_halfway_changes_nothing(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-DUP-009"""
    account = await _account(session)
    food, twin = await _category(session, "Jedzenie"), await _category(session, "JEDZENIE")
    keep, other = await _tx(session, account), await _tx(session, account, category_id=twin)
    tables: list[Table] = Base.metadata.sorted_tables
    before = {t.name: await _rows(session, t.name) for t in tables if t.schema is None}

    async def _break() -> None:
        await session.flush()
        raise RuntimeError("the connection broke")

    monkeypatch.setattr(session, "commit", _break)
    with pytest.raises(RuntimeError):
        await _merge_transactions(session, keep, other)
    with pytest.raises(RuntimeError):
        await _merge_categories(session, food, twin)

    assert {t.name: await _rows(session, t.name) for t in tables if t.schema is None} == before


# ── Merging categories ───────────────────────────────────────────────────────


async def test_everything_that_names_a_category_moves(session: AsyncSession) -> None:
    """Covers: KAL-DUP-007"""
    account = await _account(session)
    keep, other = await _category(session, "Ogród"), await _category(session, "ogrod")
    child = await _category(session, "Sadzonki", parent_id=other)
    transaction = await _tx(session, account, category_id=other)
    split = await _add(
        session,
        TransactionSplit(transaction_id=transaction, category_id=other, amount=Decimal("50")),
    )
    fund = await _add(
        session,
        ReserveFund(
            name="Ogród",
            kind=ReserveFundKind.IRREGULAR,
            target_amount=Decimal("0"),
            backing_category_id=other,
        ),
    )
    plan = PlannedTransaction(
        name="Ziemia",
        amount=Decimal("50.00"),
        type=TransactionType.EXPENSE,
        account_id=account,
        category_id=other,
        frequency=RecurrenceFrequency.YEARLY,
        start_date=DAY,
    )
    moved: list[tuple[Any, int, str]] = [
        (Category, child, "parent_id"),
        (Transaction, transaction, "category_id"),
        (TransactionSplit, split, "category_id"),
        (ReserveFund, fund, "backing_category_id"),
        (
            CategorisationRule,
            await _add(session, CategorisationRule(pattern="OBI", category_id=other)),
            "category_id",
        ),
        (PlannedTransaction, await _add(session, plan), "category_id"),
        (
            IrregularItem,
            await _add(
                session,
                IrregularItem(
                    fund_id=fund, name="Kosiarka", yearly_amount=Decimal("900"), category_id=other
                ),
            ),
            "category_id",
        ),
        (
            Subscription,
            await _add(
                session,
                Subscription(
                    name="Magazyn", amount=Decimal("9"), cadence_days=30, category_id=other
                ),
            ),
            "category_id",
        ),
        (
            Budget,
            await _add(
                session, Budget(category_id=other, amount=Decimal("80"), month=5, year=2026)
            ),
            "category_id",
        ),
    ]

    assert await _merge_categories(session, keep, other) == 1

    assert await session.get(Category, other) is None
    for model, row_id, column in moved:
        row = await session.get(model, row_id)
        assert row is not None, model
        assert getattr(row, column) == keep, model


async def test_saved_reports_and_yearly_plans_follow(session: AsyncSession) -> None:
    """Covers: KAL-DUP-007 — they name categories in their text, not by a foreign key."""
    keep, other = await _category(session, "Ogród"), await _category(session, "ogrod")
    third = await _category(session, "Auto")
    report = await _add(
        session,
        SavedReport(name="Dom", config=json.dumps({"category_ids": [other, keep, third], "x": 1})),
    )
    untouched = await _add(session, SavedReport(name="Auto", config='{"category_ids":[]}'))
    payload = YearlyPlanPayload(
        year=2027,
        fixed_lines=[
            FixedLine(name="Działka", amount=Decimal("1200.00"), category_id=other),
            FixedLine(name="Inne", amount=Decimal("10.00")),
        ],
        variable_lines=[VariableLine(name="Sadzonki", amount=Decimal("600.00"), category_id=other)],
    )
    await YearlyPlanService(session).upsert(payload)

    await _merge_categories(session, keep, other)

    changed = await session.get(SavedReport, report)
    same = await session.get(SavedReport, untouched)
    assert changed is not None
    assert same is not None
    assert json.loads(changed.config) == {"category_ids": [keep, third], "x": 1}
    assert same.config == '{"category_ids":[]}'
    plan = await YearlyPlanService(session).get_payload(2027)
    assert [(line.name, line.amount, line.category_id) for line in plan.fixed_lines] == [
        ("Działka", Decimal("1200.00"), keep),
        ("Inne", Decimal("10.00"), None),
    ]
    assert [line.category_id for line in plan.variable_lines] == [keep]


async def test_one_budget_a_month_is_left(session: AsyncSession) -> None:
    """Covers: KAL-DUP-007 — the kept category's own; without one, the oldest."""
    keep, second, third = [await _category(session, n) for n in ("Dom", "DOM", "dom")]
    for category, month, amount in (
        (keep, 4, "500"),
        (third, 4, "300"),
        (third, 5, "70"),
        (second, 5, "60"),
    ):
        await _add(
            session, Budget(category_id=category, amount=Decimal(amount), month=month, year=2026)
        )
    group = (await DedupeService(session).redundant_categories())[0]
    assert group.shared_budget_months == 2

    await _merge_categories(session, keep, second, third)

    budgets = (await session.execute(select(Budget).order_by(Budget.month))).scalars().all()
    assert [(b.category_id, b.month, b.amount) for b in budgets] == [
        (keep, 4, Decimal("500.00")),
        (keep, 5, Decimal("70.00")),
    ]


async def test_a_child_that_replaces_its_parent_becomes_the_parent(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008 — and never its own."""
    parent = await _category(session, "Auto")
    child = await _category(session, "auto", parent_id=parent)
    sibling = await _category(session, "Paliwo", parent_id=parent)

    assert await _merge_categories(session, child, parent) == 1

    rows = (await session.execute(select(Category.id, Category.parent_id))).all()
    assert {tuple(row) for row in rows} == {(child, None), (sibling, child)}


async def test_a_parent_absorbs_its_child(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008"""
    parent = await _category(session, "Auto")
    child = await _category(session, "auto", parent_id=parent)
    sibling = await _category(session, "Paliwo", parent_id=parent)

    assert await _merge_categories(session, parent, child) == 1

    rows = (await session.execute(select(Category.id, Category.parent_id))).all()
    assert {tuple(row) for row in rows} == {(parent, None), (sibling, parent)}


async def _refused(session: AsyncSession, keep: int, *others: int) -> ConflictError:
    before = await _rows(session, "categories")
    with pytest.raises(ConflictError) as refused:
        await _merge_categories(session, keep, *others)
    assert await _rows(session, "categories") == before
    return refused.value


async def test_the_root_of_the_subscriptions_is_only_kept(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008"""
    root = await _category(session, "Subskrypcje", is_subscriptions_root=True)
    other = await _category(session, "subskrypcje")
    account = await _account(session)
    for _ in range(3):
        await _tx(session, account, category_id=other)

    group = (await DedupeService(session).redundant_categories())[0]
    assert group.keeper_id == root
    refusal = await _refused(session, other, root)
    assert refusal.message_key == "errors.housekeeping.keep_subscriptions_root"
    assert refusal.params == {"name": "Subskrypcje"}
    assert await _merge_categories(session, root, other) == 1


async def test_income_is_not_merged_into_spending(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008"""
    spending = await _category(session, "Premia")
    income = await _category(session, "premia", type=CategoryType.INCOME)
    refusal = await _refused(session, spending, income)
    assert refusal.message_key == "errors.housekeeping.mixed_types"


async def test_no_third_level_appears(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008 — the pages show two."""
    auto = await _category(session, "Auto")
    nested = await _category(session, "Serwis", parent_id=auto)
    top = await _category(session, "serwis")
    await _category(session, "Opony", parent_id=top)
    account = await _account(session)
    await _tx(session, account, category_id=nested)

    group = (await DedupeService(session).redundant_categories())[0]
    assert group.keeper_id == top
    refusal = await _refused(session, nested, top)
    assert refusal.message_key == "errors.housekeeping.third_level"
    assert refusal.params == {"name": "serwis"}
    assert await _merge_categories(session, top, nested) == 1


async def test_two_children_with_one_name_are_merged_first(session: AsyncSession) -> None:
    """Covers: KAL-DUP-008"""
    first, second = await _category(session, "Dom"), await _category(session, "dom")
    for parent in (first, second):
        await _category(session, "Remont", parent_id=parent)
    refusal = await _refused(session, first, second)
    assert refusal.message_key == "errors.housekeeping.children_share_a_name"
    assert refusal.params == {"name": "Remont"}


async def test_merged_categories_are_not_merged_again(session: AsyncSession) -> None:
    """Covers: KAL-DUP-009"""
    keep, other, third = [await _category(session, n) for n in ("Dom", "DOM", "dom")]
    assert await _merge_categories(session, keep, other) == 1
    for again in ((keep, other), (other, keep), (keep, third, other)):
        with pytest.raises(NotFoundError):
            await _merge_categories(session, *again)
    with pytest.raises(ValidationError):
        await _merge_categories(session, keep, keep, third)
    assert {row[0] for row in await _rows(session, "categories")} == {keep, third}
