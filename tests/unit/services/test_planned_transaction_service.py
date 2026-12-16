# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for PlannedTransactionService.

Note: The PlannedTransaction model does not have `occurrence_limit` or
`destination_account_id` fields. Tests for those concepts are omitted.
Transfers (income/expense) are tested via TransactionType.
"""

from __future__ import annotations

import datetime
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError as SchemaError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.planned_occurrence_skip import PlannedOccurrenceSkip
from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.payee import PayeeCreate
from kaleta.schemas.planned_transaction import PlannedTransactionCreate, PlannedTransactionUpdate
from kaleta.services import (
    AccountService,
    CategoryService,
    PayeeService,
    PlannedTransactionService,
)

# ── Fixtures & helpers ─────────────────────────────────────────────────────────


@pytest.fixture
def svc(session: AsyncSession) -> PlannedTransactionService:
    return PlannedTransactionService(session)


async def _make_account(session: AsyncSession, name: str = "Checking") -> int:
    acc = await AccountService(session).create(AccountCreate(name=name, type=AccountType.CHECKING))
    return acc.id


async def _make_category(
    session: AsyncSession,
    name: str = "Bills",
    cat_type: CategoryType = CategoryType.EXPENSE,
) -> int:
    cat = await CategoryService(session).create(CategoryCreate(name=name, type=cat_type))
    return cat.id


def _pt(account_id: int, **kwargs) -> PlannedTransactionCreate:
    defaults: dict = {
        "name": "Rent",
        "amount": Decimal("1000.00"),
        "type": TransactionType.EXPENSE,
        "account_id": account_id,
        "frequency": RecurrenceFrequency.MONTHLY,
        "start_date": datetime.date(2025, 1, 1),
    }
    defaults.update(kwargs)
    return PlannedTransactionCreate(**defaults)


# ── Create ─────────────────────────────────────────────────────────────────────


class TestPlannedTransactionCreate:
    async def test_create_monthly_returns_object_with_id(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id, frequency=RecurrenceFrequency.MONTHLY))
        assert pt.id is not None
        assert pt.name == "Rent"
        assert pt.frequency == RecurrenceFrequency.MONTHLY
        assert pt.amount == Decimal("1000.00")

    async def test_create_weekly(self, svc: PlannedTransactionService, session: AsyncSession):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id, name="Groceries", frequency=RecurrenceFrequency.WEEKLY))
        assert pt.frequency == RecurrenceFrequency.WEEKLY

    async def test_create_yearly(self, svc: PlannedTransactionService, session: AsyncSession):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id, name="Insurance", frequency=RecurrenceFrequency.YEARLY))
        assert pt.frequency == RecurrenceFrequency.YEARLY

    async def test_create_with_end_date(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        end = datetime.date(2025, 12, 31)
        pt = await svc.create(_pt(acc_id, end_date=end))
        assert pt.end_date == end

    async def test_create_without_end_date_is_open_ended(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        assert pt.end_date is None

    async def test_create_as_transfer_type_income(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Income type can be used to represent a recurring transfer in."""
        src_id = await _make_account(session, name="Source")
        pt = await svc.create(
            _pt(
                src_id,
                name="Salary",
                type=TransactionType.INCOME,
                frequency=RecurrenceFrequency.MONTHLY,
            )
        )
        assert pt.type == TransactionType.INCOME
        assert pt.account_id == src_id

    async def test_create_as_transfer_type_expense(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Expense type on a second account represents the destination side of a transfer."""
        dst_id = await _make_account(session, name="Destination")
        pt = await svc.create(
            _pt(
                dst_id,
                name="Savings Transfer",
                type=TransactionType.EXPENSE,
                frequency=RecurrenceFrequency.MONTHLY,
            )
        )
        assert pt.type == TransactionType.EXPENSE
        assert pt.account_id == dst_id

    async def test_create_with_category(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        cat_id = await _make_category(session)
        pt = await svc.create(_pt(acc_id, category_id=cat_id))
        assert pt.category_id == cat_id

    async def test_create_is_active_by_default(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        assert pt.is_active is True


# ── Read ───────────────────────────────────────────────────────────────────────


class TestPlannedTransactionRead:
    async def test_get_nonexistent_returns_none(self, svc: PlannedTransactionService):
        assert await svc.get(99999) is None

    async def test_get_existing_returns_object(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        created = await svc.create(_pt(acc_id))
        fetched = await svc.get(created.id)
        assert fetched is not None
        assert fetched.id == created.id

    async def test_list_returns_all_created(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, name="A"))
        await svc.create(_pt(acc_id, name="B"))
        result = await svc.list()
        assert len(result) == 2


# ── Toggle active ──────────────────────────────────────────────────────────────


class TestPlannedTransactionToggleActive:
    async def test_toggle_active_to_inactive(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        assert pt.is_active is True
        toggled = await svc.toggle_active(pt.id)
        assert toggled is not None
        assert toggled.is_active is False

    async def test_toggle_inactive_to_active(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id, is_active=False))
        toggled = await svc.toggle_active(pt.id)
        assert toggled is not None
        assert toggled.is_active is True

    async def test_toggle_nonexistent_returns_none(self, svc: PlannedTransactionService):
        assert await svc.toggle_active(99999) is None

    async def test_double_toggle_restores_original_state(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        await svc.toggle_active(pt.id)
        restored = await svc.toggle_active(pt.id)
        assert restored is not None
        assert restored.is_active is True


# ── List filtering ─────────────────────────────────────────────────────────────


class TestPlannedTransactionList:
    async def test_list_returns_active_and_inactive(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """list() without filtering returns all records regardless of is_active."""
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, name="Active", is_active=True))
        await svc.create(_pt(acc_id, name="Inactive", is_active=False))
        result = await svc.list()
        assert len(result) == 2

    async def test_list_active_only_via_get_occurrences(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """get_occurrences(active_only=True) excludes inactive planned transactions."""
        acc_id = await _make_account(session)
        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 12, 31)

        await svc.create(
            _pt(acc_id, name="Active", is_active=True, start_date=datetime.date(2025, 6, 1))
        )
        inactive = await svc.create(
            _pt(acc_id, name="Inactive", is_active=True, start_date=datetime.date(2025, 6, 1))
        )
        await svc.toggle_active(inactive.id)

        active_occs = await svc.get_occurrences(start, end, active_only=True)
        all_occs = await svc.get_occurrences(start, end, active_only=False)

        active_names = {o.name for o in active_occs}
        all_names = {o.name for o in all_occs}

        assert "Active" in active_names
        assert "Inactive" not in active_names
        assert "Inactive" in all_names


# ── Update ─────────────────────────────────────────────────────────────────────


class TestPlannedTransactionUpdate:
    async def test_update_nonexistent_returns_none(self, svc: PlannedTransactionService):
        assert await svc.update(99999, PlannedTransactionUpdate(name="x")) is None

    async def test_update_name(self, svc: PlannedTransactionService, session: AsyncSession):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        updated = await svc.update(pt.id, PlannedTransactionUpdate(name="New Name"))
        assert updated is not None
        assert updated.name == "New Name"


class TestPlannedTransactionUpdatePayeeAndTarget:
    """A plan's payee and target account can be set and cleared after creation."""

    async def test_update_sets_then_clears_payee(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        payee = await PayeeService(session).create(PayeeCreate(name="Wodociągi Miejskie"))
        pt = await svc.create(_pt(acc_id, name="Water"))
        assert pt.payee_id is None

        stored = await svc.update(pt.id, PlannedTransactionUpdate(payee_id=payee.id))
        assert stored is not None
        assert stored.payee_id == payee.id

        cleared = await svc.update(pt.id, PlannedTransactionUpdate(payee_id=None))
        assert cleared is not None
        assert cleared.payee_id is None

    async def test_update_leaves_payee_alone_when_not_sent(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        payee = await PayeeService(session).create(PayeeCreate(name="Ubezpieczyciel"))
        pt = await svc.create(_pt(acc_id, payee_id=payee.id))
        updated = await svc.update(pt.id, PlannedTransactionUpdate(name="Insurance"))
        assert updated is not None
        assert updated.payee_id == payee.id

    async def test_update_unknown_payee_is_refused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        with pytest.raises(ValidationError) as exc:
            await svc.update(pt.id, PlannedTransactionUpdate(payee_id=999999))
        assert exc.value.code == "unknown_payee"

    async def test_target_on_expense_is_refused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Main")
        savings_id = await _make_account(session, name="Savings")
        pt = await svc.create(_pt(acc_id))
        with pytest.raises(ValidationError) as exc:
            await svc.update(pt.id, PlannedTransactionUpdate(target_account_id=savings_id))
        assert exc.value.code == "target_requires_transfer"
        assert (await svc.get(pt.id)).target_account_id is None

    async def test_target_equal_to_account_is_refused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Main")
        pt = await svc.create(_pt(acc_id, type=TransactionType.TRANSFER))
        with pytest.raises(ValidationError) as exc:
            await svc.update(pt.id, PlannedTransactionUpdate(target_account_id=acc_id))
        assert exc.value.code == "target_is_source"

    async def test_turning_a_transfer_with_target_into_expense_is_refused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Main")
        savings_id = await _make_account(session, name="Savings")
        pt = await svc.create(
            _pt(acc_id, type=TransactionType.TRANSFER, target_account_id=savings_id)
        )
        with pytest.raises(ValidationError) as exc:
            await svc.update(pt.id, PlannedTransactionUpdate(type=TransactionType.EXPENSE))
        assert exc.value.code == "target_requires_transfer"

    async def test_target_on_transfer_posts_two_linked_legs(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Main")
        savings_id = await _make_account(session, name="Savings")
        pt = await svc.create(
            _pt(
                acc_id,
                name="To savings",
                amount=Decimal("300.00"),
                type=TransactionType.TRANSFER,
                start_date=datetime.date(2025, 1, 10),
            )
        )
        updated = await svc.update(pt.id, PlannedTransactionUpdate(target_account_id=savings_id))
        assert updated is not None
        assert updated.target_account_id == savings_id

        leg = await svc.post_occurrence(pt.id, datetime.date(2025, 1, 10))
        assert leg.linked_transaction_id is not None
        from kaleta.models.transaction import Transaction

        other = await session.get(Transaction, leg.linked_transaction_id)
        assert other is not None
        assert {leg.account_id, other.account_id} == {acc_id, savings_id}
        assert other.linked_transaction_id == leg.id

    async def test_unknown_field_is_refused(self):
        with pytest.raises(SchemaError):
            PlannedTransactionUpdate.model_validate({"foo": 1})


# ── Delete ─────────────────────────────────────────────────────────────────────


class TestPlannedTransactionDelete:
    async def test_delete_existing(self, svc: PlannedTransactionService, session: AsyncSession):
        acc_id = await _make_account(session)
        pt = await svc.create(_pt(acc_id))
        assert await svc.delete(pt.id) is True
        assert await svc.get(pt.id) is None

    async def test_delete_nonexistent(self, svc: PlannedTransactionService):
        assert await svc.delete(99999) is False


# ── Occurrence generation ──────────────────────────────────────────────────────


class TestGetOccurrences:
    async def test_monthly_generates_multiple_occurrences(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        occs = await svc.get_occurrences(datetime.date(2025, 1, 1), datetime.date(2025, 6, 30))
        # Should have occurrences in Feb, Mar, Apr, May, Jun (5) since start=Jan 1
        # and we need dates strictly advancing from start_date into the window
        assert len(occs) >= 2

    async def test_weekly_generates_more_occurrences_than_monthly(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Weekly",
                frequency=RecurrenceFrequency.WEEKLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        await svc.create(
            _pt(
                acc_id,
                name="Monthly",
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        occs = await svc.get_occurrences(datetime.date(2025, 1, 1), datetime.date(2025, 3, 31))
        weekly = [o for o in occs if o.name == "Weekly"]
        monthly = [o for o in occs if o.name == "Monthly"]
        assert len(weekly) > len(monthly)

    async def test_end_date_limits_occurrences(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
                end_date=datetime.date(2025, 3, 31),
            )
        )
        occs = await svc.get_occurrences(datetime.date(2025, 1, 1), datetime.date(2025, 12, 31))
        # No occurrence should fall after March 31
        for occ in occs:
            assert occ.date <= datetime.date(2025, 3, 31)

    async def test_occurrences_sorted_by_date(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(acc_id, frequency=RecurrenceFrequency.MONTHLY, start_date=datetime.date(2025, 1, 1))
        )
        occs = await svc.get_occurrences(datetime.date(2025, 1, 1), datetime.date(2025, 6, 30))
        dates = [o.date for o in occs]
        assert dates == sorted(dates)


# ── Payment Calendar grid ──────────────────────────────────────────────────────


class TestGridForMonth:
    async def test_empty_month_returns_no_days(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, start_date=datetime.date(2030, 1, 1)))
        grid = await svc.grid_for_month(2025, 6)
        assert grid.year == 2025 and grid.month == 6
        assert grid.days == {}
        assert grid.overdue == []

    async def test_single_once_occurrence_populates_one_day(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 10),
                amount=Decimal("1500.00"),
                type=TransactionType.EXPENSE,
            )
        )
        grid = await svc.grid_for_month(2025, 6)
        day = grid.days[datetime.date(2025, 6, 10)]
        assert day.outflow == Decimal("1500.00")
        assert day.inflow == Decimal("0")
        assert day.net == Decimal("-1500.00")
        assert len(day.occurrences) == 1

    async def test_multiple_plans_same_day_aggregate(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        d = datetime.date(2025, 6, 15)
        await svc.create(
            _pt(
                acc_id,
                name="Salary",
                frequency=RecurrenceFrequency.ONCE,
                start_date=d,
                amount=Decimal("5000"),
                type=TransactionType.INCOME,
            )
        )
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                frequency=RecurrenceFrequency.ONCE,
                start_date=d,
                amount=Decimal("1500"),
                type=TransactionType.EXPENSE,
            )
        )
        await svc.create(
            _pt(
                acc_id,
                name="Internet",
                frequency=RecurrenceFrequency.ONCE,
                start_date=d,
                amount=Decimal("100"),
                type=TransactionType.EXPENSE,
            )
        )
        grid = await svc.grid_for_month(2025, 6)
        cell = grid.days[d]
        assert cell.inflow == Decimal("5000")
        assert cell.outflow == Decimal("1600")
        assert cell.net == Decimal("3400")
        assert len(cell.occurrences) == 3

    async def test_monthly_recurrence_hits_month(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        grid = await svc.grid_for_month(2025, 6)
        assert datetime.date(2025, 6, 1) in grid.days

    async def test_overdue_bucket_picks_up_prior_month(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Missed Bill",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 5, 20),
                amount=Decimal("200"),
                type=TransactionType.EXPENSE,
            )
        )
        grid = await svc.grid_for_month(2025, 6, overdue_window_days=30)
        assert any(o.name == "Missed Bill" for o in grid.overdue)
        assert grid.days == {}

    async def test_overdue_window_respected(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Ancient",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 1, 10),
                type=TransactionType.EXPENSE,
            )
        )
        grid = await svc.grid_for_month(2025, 6, overdue_window_days=30)
        assert grid.overdue == []

    async def test_active_only_excludes_paused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        paused = await svc.create(
            _pt(
                acc_id,
                name="Paused",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 10),
            )
        )
        await svc.toggle_active(paused.id)
        grid = await svc.grid_for_month(2025, 6, active_only=True)
        assert grid.days == {}
        grid_all = await svc.grid_for_month(2025, 6, active_only=False)
        assert datetime.date(2025, 6, 10) in grid_all.days

    async def test_account_filter(self, svc: PlannedTransactionService, session: AsyncSession):
        a1 = await _make_account(session, name="A1")
        a2 = await _make_account(session, name="A2")
        await svc.create(
            _pt(
                a1,
                name="On A1",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 5),
            )
        )
        await svc.create(
            _pt(
                a2,
                name="On A2",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 5),
            )
        )
        grid = await svc.grid_for_month(2025, 6, account_id=a1)
        cell = grid.days[datetime.date(2025, 6, 5)]
        assert [o.name for o in cell.occurrences] == ["On A1"]

    async def test_totals_across_month(self, svc: PlannedTransactionService, session: AsyncSession):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Salary",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 1),
                amount=Decimal("5000"),
                type=TransactionType.INCOME,
            )
        )
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 6, 5),
                amount=Decimal("1500"),
                type=TransactionType.EXPENSE,
            )
        )
        grid = await svc.grid_for_month(2025, 6)
        assert grid.total_inflow() == Decimal("5000")
        assert grid.total_outflow() == Decimal("1500")
        assert grid.total_net() == Decimal("3500")


# ── Posting due occurrences ───────────────────────────────────────────────────


class TestPostOccurrence:
    async def test_post_creates_linked_transaction(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-015"""
        acc_id = await _make_account(session, name="PKO Main")
        pt = await svc.create(
            _pt(
                acc_id,
                name="Netflix",
                amount=Decimal("49.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 15),
            )
        )
        tx = await svc.post_occurrence(pt.id, datetime.date(2025, 1, 15))
        assert tx.amount == Decimal("49.00")
        assert tx.date == datetime.date(2025, 1, 15)
        assert tx.account_id == acc_id
        assert tx.planned_transaction_id == pt.id
        assert tx.description == "Netflix"

    async def test_repost_is_idempotent(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-017"""
        acc_id = await _make_account(session, name="PKO Main")
        pt = await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        first = await svc.post_occurrence(pt.id, datetime.date(2025, 1, 1))
        second = await svc.post_occurrence(pt.id, datetime.date(2025, 1, 1))
        assert first.id == second.id
        from sqlalchemy import func, select

        from kaleta.models.transaction import Transaction

        count = await session.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(
                Transaction.planned_transaction_id == pt.id,
                Transaction.date == datetime.date(2025, 1, 1),
            )
        )
        assert count == 1


class TestPostOccurrences:
    """The overdue strip on the Payment Calendar posts the list it drew."""

    async def test_it_posts_the_list_it_was_given_and_no_more(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-020

        `post_due` would take the whole window; this takes two of its four
        occurrences, which is what a button labelled "Post 2" has to do.
        """
        acc_id = await _make_account(session, name="PKO Main")
        pt = await svc.create(
            _pt(
                acc_id,
                name="Groceries",
                amount=Decimal("300.00"),
                frequency=RecurrenceFrequency.WEEKLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        window = await svc.get_occurrences(
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 22),
            exclude_posted=True,
        )
        assert len(window) == 4

        posted = await svc.post_occurrences(window[:2])

        assert len(posted) == 2
        assert {tx.date for tx in posted} == {
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 8),
        }
        assert all(tx.planned_transaction_id == pt.id for tx in posted)
        left = await svc.get_occurrences(
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 22),
            exclude_posted=True,
        )
        assert {o.date for o in left} == {
            datetime.date(2025, 1, 15),
            datetime.date(2025, 1, 22),
        }

    async def test_reposting_the_same_list_creates_nothing_new(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-017"""
        acc_id = await _make_account(session)
        pt = await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        window = await svc.get_occurrences(
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 31),
            exclude_posted=True,
        )
        first = await svc.post_occurrences(window)
        again = await svc.post_occurrences(window)
        assert [tx.id for tx in first] == [tx.id for tx in again]
        assert all(tx.planned_transaction_id == pt.id for tx in first)

    async def test_an_empty_list_posts_nothing(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        assert await svc.post_occurrences([]) == []

    async def test_the_same_occurrence_twice_is_one_row_and_one_answer(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-017

        A caller counts what came back to say how many it posted, so one
        ledger row must not answer twice.
        """
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        window = await svc.get_occurrences(
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 31),
            exclude_posted=True,
        )
        assert len(window) == 1

        posted = await svc.post_occurrences([window[0], window[0]])

        assert len(posted) == 1
        assert posted[0].date == datetime.date(2025, 1, 1)

    async def test_one_bad_item_leaves_the_whole_set_unwritten(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """The docstring says the set lands or none of it does; this is that.

        The commit is at the end, so a plan that has been deleted between
        the strip being drawn and its button being pressed takes the first
        item down with it rather than leaving half a batch behind.
        """
        from sqlalchemy import func, select

        from kaleta.models.transaction import Transaction

        acc_id = await _make_account(session)
        pt = await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        pt_id = pt.id
        good = await svc.get_occurrences(
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 31),
            exclude_posted=True,
        )
        assert good
        gone = replace(good[0], planned_id=good[0].planned_id + 1000)

        with pytest.raises(NotFoundError):
            await svc.post_occurrences([*good, gone])

        await session.rollback()
        count = await session.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(Transaction.planned_transaction_id == pt_id)
        )
        assert count == 0


class TestPostDue:
    async def test_post_all_due_posts_weekly_window(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-016"""
        acc_id = await _make_account(session, name="PKO Main")
        pt = await svc.create(
            _pt(
                acc_id,
                name="Groceries",
                amount=Decimal("300.00"),
                frequency=RecurrenceFrequency.WEEKLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        posted = await svc.post_due(
            as_of=datetime.date(2025, 1, 15),
            lookback_days=30,
        )
        assert len(posted) == 3
        assert all(tx.planned_transaction_id == pt.id for tx in posted)
        assert {tx.date for tx in posted} == {
            datetime.date(2025, 1, 1),
            datetime.date(2025, 1, 8),
            datetime.date(2025, 1, 15),
        }

    async def test_post_due_skips_already_posted(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """Covers: KAL-PLN-017"""
        acc_id = await _make_account(session)
        pt = await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2025, 1, 1),
            )
        )
        await svc.post_occurrence(pt.id, datetime.date(2025, 1, 1))
        again = await svc.post_due(
            as_of=datetime.date(2025, 1, 10),
            lookback_days=30,
            planned_id=pt.id,
        )
        assert again == []

    async def test_posted_occurrence_leaves_overdue_bucket(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        pt = await svc.create(
            _pt(
                acc_id,
                name="Netflix",
                amount=Decimal("49.00"),
                frequency=RecurrenceFrequency.ONCE,
                start_date=datetime.date(2025, 5, 20),
            )
        )
        grid_before = await svc.grid_for_month(2025, 6, overdue_window_days=30)
        assert any(o.planned_id == pt.id for o in grid_before.overdue)
        await svc.post_occurrence(pt.id, datetime.date(2025, 5, 20))
        grid_after = await svc.grid_for_month(2025, 6, overdue_window_days=30)
        assert not any(o.planned_id == pt.id for o in grid_after.overdue)


# ── Upcoming rows for the ledger ───────────────────────────────────────────────


class TestUpcomingForLedger:
    """Covers: KAL-PLN-011, KAL-PLN-021"""

    async def test_the_window_holds_only_what_falls_inside_it(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2026, 3, 5),
            )
        )
        occs = await svc.upcoming_for_ledger(datetime.date(2026, 3, 3), datetime.date(2026, 3, 10))
        assert [o.date for o in occs] == [datetime.date(2026, 3, 5)]

    async def test_the_wider_window_shows_the_repeats_the_narrow_one_cuts_off(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Groceries",
                frequency=RecurrenceFrequency.WEEKLY,
                start_date=datetime.date(2026, 3, 13),
            )
        )
        seven = await svc.upcoming_for_ledger(
            datetime.date(2026, 3, 10), datetime.date(2026, 3, 17)
        )
        thirty = await svc.upcoming_for_ledger(
            datetime.date(2026, 3, 10), datetime.date(2026, 4, 9)
        )

        assert [o.date for o in seven] == [datetime.date(2026, 3, 13)]
        assert [o.date for o in thirty] == [
            datetime.date(2026, 3, 13),
            datetime.date(2026, 3, 20),
            datetime.date(2026, 3, 27),
            datetime.date(2026, 4, 3),
        ]

    async def test_an_inverted_window_asks_the_database_for_nothing(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, start_date=datetime.date(2026, 3, 5)))
        assert (
            await svc.upcoming_for_ledger(datetime.date(2026, 3, 10), datetime.date(2026, 3, 3))
            == []
        )

    async def test_the_account_filter_hides_another_account_s_plan(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        mine = await _make_account(session, "PKO Main")
        theirs = await _make_account(session, "mBank Savings")
        await svc.create(_pt(mine, name="Mine", start_date=datetime.date(2026, 3, 5)))
        await svc.create(_pt(theirs, name="Theirs", start_date=datetime.date(2026, 3, 6)))

        occs = await svc.upcoming_for_ledger(
            datetime.date(2026, 3, 1),
            datetime.date(2026, 3, 31),
            account_ids=[mine],
        )
        assert [o.name for o in occs] == ["Mine"]

    async def test_the_type_filter_keeps_only_its_own_kind(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Salary",
                type=TransactionType.INCOME,
                start_date=datetime.date(2026, 3, 5),
            )
        )
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                type=TransactionType.EXPENSE,
                start_date=datetime.date(2026, 3, 6),
            )
        )

        occs = await svc.upcoming_for_ledger(
            datetime.date(2026, 3, 1),
            datetime.date(2026, 3, 31),
            tx_types=[TransactionType.INCOME],
        )
        assert [o.name for o in occs] == ["Salary"]

    async def test_the_search_matches_the_plan_name_case_insensitively(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, name="Netflix", start_date=datetime.date(2026, 3, 5)))
        await svc.create(_pt(acc_id, name="Rent", start_date=datetime.date(2026, 3, 6)))

        occs = await svc.upcoming_for_ledger(
            datetime.date(2026, 3, 1),
            datetime.date(2026, 3, 31),
            search="netfl",
        )
        assert [o.name for o in occs] == ["Netflix"]

    async def test_an_inactive_plan_never_reaches_the_ledger(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(acc_id, name="Paused", is_active=False, start_date=datetime.date(2026, 3, 5))
        )
        assert (
            await svc.upcoming_for_ledger(datetime.date(2026, 3, 1), datetime.date(2026, 3, 31))
            == []
        )

    async def test_an_occurrence_already_posted_is_not_promised_again(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        plan = await svc.create(_pt(acc_id, name="Rent", start_date=datetime.date(2026, 3, 5)))
        await svc.post_occurrence(plan.id, datetime.date(2026, 3, 5))

        occs = await svc.upcoming_for_ledger(datetime.date(2026, 3, 1), datetime.date(2026, 3, 31))
        assert occs == []


class TestBuildUpcomingRows:
    """Covers: KAL-PLN-011"""

    async def test_a_row_carries_the_marks_that_tell_it_from_a_record(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session, "PKO Main")
        cat_id = await _make_category(session, "Bills")
        await svc.create(
            _pt(
                acc_id,
                name="Rent",
                amount=Decimal("2500.00"),
                category_id=cat_id,
                start_date=datetime.date(2026, 3, 13),
                frequency=RecurrenceFrequency.WEEKLY,
            )
        )
        occs = await svc.upcoming_for_ledger(datetime.date(2026, 3, 10), datetime.date(2026, 3, 17))
        rows = PlannedTransactionService.build_upcoming_rows(occs, datetime.date(2026, 3, 10))

        assert len(rows) == 1
        row = rows[0]
        assert row["is_planned"] is True
        assert row["days_ahead"] == 3
        assert row["date"] == "2026-03-13"
        assert row["date_short"] == "13.03"
        assert row["account"] == "PKO Main"
        assert row["description"] == "Rent"
        assert row["category"] == "Bills"
        assert row["amount"] == "-2,500.00"
        assert row["tags_data"] == []

    async def test_the_row_id_can_never_be_mistaken_for_a_transaction_id(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        plan = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 3, 13)))
        occs = await svc.upcoming_for_ledger(datetime.date(2026, 3, 10), datetime.date(2026, 3, 17))
        rows = PlannedTransactionService.build_upcoming_rows(occs, datetime.date(2026, 3, 10))

        assert rows[0]["id"] == f"planned:{plan.id}:2026-03-13"
        assert rows[0]["planned_id"] == plan.id

    async def test_a_plan_with_no_category_shows_an_em_dash(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(_pt(acc_id, start_date=datetime.date(2026, 3, 13)))
        occs = await svc.upcoming_for_ledger(datetime.date(2026, 3, 10), datetime.date(2026, 3, 17))
        rows = PlannedTransactionService.build_upcoming_rows(occs, datetime.date(2026, 3, 10))
        assert rows[0]["category"] == "—"


WINDOW_TODAY = datetime.date(2026, 3, 10)


class TestUpcomingWindow:
    """Covers: KAL-PLN-011, KAL-PLN-012"""

    def test_off_opens_no_window(self) -> None:
        assert (
            PlannedTransactionService.upcoming_window(
                0, today=WINDOW_TODAY, date_from=None, date_to=None
            )
            is None
        )

    def test_seven_days_runs_from_today_to_the_seventh_day(self) -> None:
        assert PlannedTransactionService.upcoming_window(
            7, today=WINDOW_TODAY, date_from=None, date_to=None
        ) == (
            datetime.date(2026, 3, 10),
            datetime.date(2026, 3, 17),
        )

    def test_thirty_days_runs_to_the_thirtieth_day(self) -> None:
        assert PlannedTransactionService.upcoming_window(
            30, today=WINDOW_TODAY, date_from=None, date_to=None
        ) == (
            datetime.date(2026, 3, 10),
            datetime.date(2026, 4, 9),
        )

    def test_a_later_date_from_moves_the_start(self) -> None:
        assert PlannedTransactionService.upcoming_window(
            30,
            today=WINDOW_TODAY,
            date_from=datetime.date(2026, 3, 20),
            date_to=None,
        ) == (datetime.date(2026, 3, 20), datetime.date(2026, 4, 9))

    def test_a_date_from_in_the_past_does_not_open_the_window_backwards(self) -> None:
        assert PlannedTransactionService.upcoming_window(
            7,
            today=WINDOW_TODAY,
            date_from=datetime.date(2026, 1, 1),
            date_to=None,
        ) == (WINDOW_TODAY, datetime.date(2026, 3, 17))

    def test_an_earlier_date_to_clips_the_end(self) -> None:
        assert PlannedTransactionService.upcoming_window(
            30,
            today=WINDOW_TODAY,
            date_from=None,
            date_to=datetime.date(2026, 3, 12),
        ) == (WINDOW_TODAY, datetime.date(2026, 3, 12))

    def test_a_range_that_ends_in_the_past_opens_nothing(self) -> None:
        assert (
            PlannedTransactionService.upcoming_window(
                7,
                today=WINDOW_TODAY,
                date_from=None,
                date_to=datetime.date(2026, 2, 1),
            )
            is None
        )


class TestPlannedRowKey:
    """Covers: KAL-PLN-022"""

    def test_the_key_round_trips(self) -> None:
        key = PlannedTransactionService.planned_row_key(9, datetime.date(2026, 3, 13))
        assert key == "planned:9:2026-03-13"
        assert PlannedTransactionService.parse_planned_row_key(key) == (
            9,
            datetime.date(2026, 3, 13),
        )

    @pytest.mark.parametrize(
        "row_key",
        [
            17,
            None,
            "17",
            "planned:9",
            "planned:9:2026-03-13:extra",
            "tx:9:2026-03-13",
            "planned:nine:2026-03-13",
            "planned:9:not-a-date",
        ],
    )
    def test_anything_that_is_not_one_of_ours_comes_back_as_none(self, row_key: object) -> None:
        assert PlannedTransactionService.parse_planned_row_key(row_key) is None


# ── Occurrences settled by an import, by hand, or skipped ─────────────────────


def _row(
    account_id: int,
    amount: str,
    day: datetime.date,
    tx_type: TransactionType = TransactionType.EXPENSE,
) -> Transaction:
    return Transaction(
        account_id=account_id,
        amount=Decimal(amount),
        type=tx_type,
        transfer_direction=TransferDirection.OUT if tx_type == TransactionType.TRANSFER else None,
        date=day,
        description="Zlecenie stałe",
        is_internal_transfer=False,
        is_split=False,
    )


async def _count(session: AsyncSession, model: type) -> int:
    return int(await session.scalar(select(func.count()).select_from(model)) or 0)


class TestMatchImported:
    async def test_a_transfer_must_match_to_the_grosz(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        await svc.create(
            _pt(
                acc_id,
                name="Na oszczędności",
                type=TransactionType.TRANSFER,
                amount=Decimal("500.00"),
                start_date=datetime.date(2026, 12, 10),
            )
        )
        off = _row(acc_id, "500.01", datetime.date(2026, 12, 10), TransactionType.TRANSFER)
        session.add(off)

        assert await svc.match_imported([off]) == 0
        assert off.planned_transaction_id is None

    async def test_a_transfer_of_the_planned_amount_matches(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(
            _pt(
                acc_id,
                name="Na oszczędności",
                type=TransactionType.TRANSFER,
                amount=Decimal("500.00"),
                start_date=datetime.date(2026, 12, 10),
            )
        )
        exact = _row(acc_id, "500.00", datetime.date(2026, 12, 11), TransactionType.TRANSFER)
        session.add(exact)

        assert await svc.match_imported([exact]) == 1
        assert exact.planned_transaction_id == planned.id
        assert exact.planned_occurrence_date == datetime.date(2026, 12, 10)

    async def test_another_account_or_type_does_not_match(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        other_id = await _make_account(session, "Oszczędności")
        await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        elsewhere = _row(other_id, "1000.00", datetime.date(2026, 12, 10))
        income = _row(acc_id, "1000.00", datetime.date(2026, 12, 10), TransactionType.INCOME)
        too_late = _row(acc_id, "1000.00", datetime.date(2026, 12, 14))
        session.add_all([elsewhere, income, too_late])

        assert await svc.match_imported([elsewhere, income, too_late]) == 0

    async def test_an_incoming_transfer_leg_does_not_pay_a_planned_transfer(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(
            _pt(
                acc_id,
                name="Na oszczędności",
                type=TransactionType.TRANSFER,
                amount=Decimal("500.00"),
                start_date=datetime.date(2026, 12, 10),
            )
        )
        incoming = _row(acc_id, "500.00", datetime.date(2026, 12, 10), TransactionType.TRANSFER)
        incoming.transfer_direction = TransferDirection.IN
        session.add(incoming)
        await session.flush()

        assert await svc.match_imported([incoming]) == 0
        assert await svc.link_candidates(planned.id, datetime.date(2026, 12, 10)) == []

    async def test_a_row_on_another_occurrence_pays_only_that_one(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        """A daily plan: the row dated 11.12 settles 11.12, never 10.12.

        Linked to 10.12, it would hold the plan's 11.12 key, and posting 11.12
        later would collide with it.
        """
        acc_id = await _make_account(session)
        planned = await svc.create(
            _pt(
                acc_id,
                name="Bilet dzienny",
                amount=Decimal("10.00"),
                frequency=RecurrenceFrequency.DAILY,
                start_date=datetime.date(2026, 12, 10),
                end_date=datetime.date(2026, 12, 11),
            )
        )
        paid = _row(acc_id, "10.00", datetime.date(2026, 12, 11))
        session.add(paid)
        await session.flush()

        assert await svc.match_imported([paid]) == 1
        assert paid.planned_transaction_id == planned.id
        assert paid.planned_occurrence_date is None


class TestSkipOccurrence:
    async def test_skipping_settles_an_overdue_occurrence_without_a_transaction(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        due = datetime.date(2026, 12, 10)
        assert [o.date for o in (await svc.grid_for_month(2027, 1)).overdue] == [due]

        await svc.skip_occurrence(planned.id, due)

        assert (await svc.grid_for_month(2027, 1)).overdue == []
        assert due not in (await svc.grid_for_month(2026, 12)).days
        assert await _count(session, Transaction) == 0
        assert [o.date for o in await svc.skipped_between(due, due)] == [due]

        assert await svc.unskip_occurrence(planned.id, due) is True
        assert [o.date for o in (await svc.grid_for_month(2027, 1)).overdue] == [due]
        assert due in (await svc.grid_for_month(2026, 12)).days

    async def test_skipping_twice_returns_the_same_skip(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        first = await svc.skip_occurrence(planned.id, datetime.date(2026, 12, 10))
        second = await svc.skip_occurrence(planned.id, datetime.date(2026, 12, 10))

        assert first.id == second.id
        assert await _count(session, PlannedOccurrenceSkip) == 1

    async def test_a_date_that_is_not_an_occurrence_is_refused(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        with pytest.raises(ValidationError):
            await svc.skip_occurrence(planned.id, datetime.date(2026, 12, 11))
        assert await svc.unskip_occurrence(planned.id, datetime.date(2026, 12, 11)) is False

    async def test_post_due_leaves_a_skipped_occurrence_alone(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        await svc.skip_occurrence(planned.id, datetime.date(2026, 12, 10))

        assert await svc.post_due(as_of=datetime.date(2026, 12, 15)) == []


class TestLinkOccurrence:
    async def test_link_candidates_are_nearby_rows_closest_amount_first(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        near = _row(acc_id, "990.00", datetime.date(2026, 12, 9))
        far_amount = _row(acc_id, "400.00", datetime.date(2026, 12, 10))
        too_far = _row(acc_id, "1000.00", datetime.date(2026, 12, 20))
        session.add_all([near, far_amount, too_far])
        await session.flush()

        candidates = await svc.link_candidates(planned.id, datetime.date(2026, 12, 10))

        assert [tx.id for tx in candidates] == [near.id, far_amount.id]

    async def test_linking_a_row_settles_the_occurrence(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(_pt(acc_id, start_date=datetime.date(2026, 12, 10)))
        paid = _row(acc_id, "1000.00", datetime.date(2026, 12, 8))
        session.add(paid)
        await session.flush()

        linked = await svc.link_occurrence(planned.id, datetime.date(2026, 12, 10), paid.id)

        assert linked.planned_occurrence_date == datetime.date(2026, 12, 10)
        assert (await svc.grid_for_month(2027, 1)).overdue == []
        with pytest.raises(ConflictError):
            await svc.link_occurrence(planned.id, datetime.date(2026, 12, 10), paid.id)

    async def test_a_row_on_another_occurrence_cannot_be_linked_here(
        self, svc: PlannedTransactionService, session: AsyncSession
    ):
        acc_id = await _make_account(session)
        planned = await svc.create(
            _pt(
                acc_id,
                name="Bilet dzienny",
                amount=Decimal("10.00"),
                frequency=RecurrenceFrequency.DAILY,
                start_date=datetime.date(2026, 12, 10),
                end_date=datetime.date(2026, 12, 11),
            )
        )
        paid = _row(acc_id, "10.00", datetime.date(2026, 12, 11))
        session.add(paid)
        await session.flush()

        assert await svc.link_candidates(planned.id, datetime.date(2026, 12, 10)) == []
        with pytest.raises(ConflictError):
            await svc.link_occurrence(planned.id, datetime.date(2026, 12, 10), paid.id)
        assert paid.planned_transaction_id is None
