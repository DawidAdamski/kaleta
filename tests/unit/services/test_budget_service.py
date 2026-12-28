# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for BudgetService."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import TransactionType, TransferDirection
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.budget import BudgetCreate, BudgetUpdate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.planned_transaction import PlannedTransactionCreate
from kaleta.schemas.transaction import TransactionCreate, TransactionSplitCreate
from kaleta.services import (
    AccountService,
    BudgetService,
    CategoryService,
    PlannedTransactionService,
    TransactionService,
)
from kaleta.services.budget_service import (
    CategoryRealization,
    RealizationNote,
    RealizationNoteKind,
    RealizationStatus,
    RealizationTotals,
    ScheduledExpense,
    YearPlanSlice,
    budget_period_for_date,
    build_category_plan_row,
    category_yearly_total,
    date_range_for_key,
    format_date_range_label,
    realization_note,
    split_plan_years,
    split_yearly_total,
    uniform_monthly_amount,
)

# ── Fixtures & helpers ─────────────────────────────────────────────────────────


@pytest.fixture
def svc(session: AsyncSession) -> BudgetService:
    return BudgetService(session)


async def _make_category(
    session: AsyncSession,
    name: str = "Food",
    cat_type: CategoryType = CategoryType.EXPENSE,
) -> int:
    cat = await CategoryService(session).create(CategoryCreate(name=name, type=cat_type))
    return cat.id


async def _make_account(session: AsyncSession, name: str = "Checking") -> int:
    acc = await AccountService(session).create(AccountCreate(name=name, type=AccountType.CHECKING))
    return acc.id


async def _make_expense(
    session: AsyncSession,
    account_id: int,
    category_id: int,
    amount: Decimal,
    date: datetime.date,
) -> None:
    await TransactionService(session).create(
        TransactionCreate(
            account_id=account_id,
            category_id=category_id,
            amount=amount,
            type=TransactionType.EXPENSE,
            date=date,
            description="test expense",
        )
    )


# ── CRUD basics ────────────────────────────────────────────────────────────────


class TestBudgetCreate:
    async def test_create_returns_object_with_id(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        budget = await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=1, year=2025)
        )
        assert budget.id is not None
        assert budget.category_id == cat_id
        assert budget.amount == Decimal("500.00")
        assert budget.month == 1
        assert budget.year == 2025

    async def test_get_nonexistent_returns_none(self, svc: BudgetService):
        assert await svc.get(99999) is None

    async def test_update_nonexistent_returns_none(self, svc: BudgetService):
        assert await svc.update(99999, BudgetUpdate(amount=Decimal("100.00"))) is None

    async def test_delete_existing(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        budget = await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("200.00"), month=3, year=2025)
        )
        assert await svc.delete(budget.id) is True
        assert await svc.get(budget.id) is None

    async def test_delete_nonexistent(self, svc: BudgetService):
        assert await svc.delete(99999) is False


class TestBudgetUpsert:
    async def test_upsert_creates_when_missing(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        budget = await svc.upsert(
            BudgetCreate(category_id=cat_id, amount=Decimal("300.00"), month=6, year=2025)
        )
        assert budget.id is not None
        assert budget.amount == Decimal("300.00")

    async def test_upsert_updates_when_existing(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        b1 = await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=6, year=2025)
        )
        b2 = await svc.upsert(
            BudgetCreate(category_id=cat_id, amount=Decimal("999.00"), month=6, year=2025)
        )
        # Same record updated, not a new row
        assert b2.id == b1.id
        assert b2.amount == Decimal("999.00")


# ── range_summary ──────────────────────────────────────────────────────────────


class TestRangeSummaryNoData:
    async def test_empty_range_returns_empty_list(self, svc: BudgetService):
        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 3, 31)
        result = await svc.range_summary(start, end)
        assert result == []

    async def test_budget_outside_range_not_included(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        # Budget in December 2024 — outside the queried Jan-Mar 2025 window
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("400.00"), month=12, year=2024)
        )
        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 3, 31)
        result = await svc.range_summary(start, end)
        assert result == []


class TestRangeSummaryBasic:
    async def test_single_month_budget_no_spending(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=1, year=2025)
        )
        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 1, 31)
        result = await svc.range_summary(start, end)

        assert len(result) == 1
        summary = result[0]
        assert summary.category_id == cat_id
        assert summary.budget_amount == Decimal("500.00")
        assert summary.actual_amount == Decimal("0.00")
        assert summary.remaining == Decimal("500.00")
        assert summary.over_budget is False

    async def test_actual_spending_correctly_summed_within_range(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("1000.00"), month=1, year=2025)
        )

        # Two expenses inside the range
        await _make_expense(session, acc_id, cat_id, Decimal("200.00"), datetime.date(2025, 1, 5))
        await _make_expense(session, acc_id, cat_id, Decimal("350.00"), datetime.date(2025, 1, 20))

        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 1, 31)
        result = await svc.range_summary(start, end)

        assert len(result) == 1
        summary = result[0]
        assert summary.actual_amount == Decimal("550.00")
        assert summary.remaining == Decimal("450.00")
        assert summary.over_budget is False

    async def test_expense_outside_range_not_counted(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=3, year=2025)
        )

        # Expense in February — before the March range start
        await _make_expense(session, acc_id, cat_id, Decimal("999.00"), datetime.date(2025, 2, 28))

        start = datetime.date(2025, 3, 1)
        end = datetime.date(2025, 3, 31)
        result = await svc.range_summary(start, end)

        assert len(result) == 1
        assert result[0].actual_amount == Decimal("0.00")

    async def test_over_budget_flag(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=4, year=2025)
        )
        await _make_expense(session, acc_id, cat_id, Decimal("150.00"), datetime.date(2025, 4, 10))

        result = await svc.range_summary(datetime.date(2025, 4, 1), datetime.date(2025, 4, 30))
        assert len(result) == 1
        assert result[0].over_budget is True

    async def test_percent_used_calculated_correctly(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("200.00"), month=5, year=2025)
        )
        await _make_expense(session, acc_id, cat_id, Decimal("50.00"), datetime.date(2025, 5, 1))

        result = await svc.range_summary(datetime.date(2025, 5, 1), datetime.date(2025, 5, 31))
        assert result[0].percent_used == pytest.approx(25.0)


class TestRangeSummaryMultiMonth:
    async def test_budget_amounts_summed_across_months(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        # Two budget months within the Q1 2025 range
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("300.00"), month=1, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("400.00"), month=2, year=2025)
        )

        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 2, 28)
        result = await svc.range_summary(start, end)

        assert len(result) == 1
        assert result[0].budget_amount == Decimal("700.00")

    async def test_multi_month_spending_aggregated(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=1, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=2, year=2025)
        )

        await _make_expense(session, acc_id, cat_id, Decimal("100.00"), datetime.date(2025, 1, 15))
        await _make_expense(session, acc_id, cat_id, Decimal("200.00"), datetime.date(2025, 2, 10))

        start = datetime.date(2025, 1, 1)
        end = datetime.date(2025, 2, 28)
        result = await svc.range_summary(start, end)

        assert result[0].budget_amount == Decimal("1000.00")
        assert result[0].actual_amount == Decimal("300.00")

    async def test_multiple_categories_sorted_by_name(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_a = await _make_category(session, name="Aaardvark")
        cat_z = await _make_category(session, name="Zebra")
        await svc.create(
            BudgetCreate(category_id=cat_z, amount=Decimal("100.00"), month=7, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_a, amount=Decimal("200.00"), month=7, year=2025)
        )

        result = await svc.range_summary(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))

        assert len(result) == 2
        assert result[0].category_name == "Aaardvark"
        assert result[1].category_name == "Zebra"

    async def test_internal_transfers_excluded_from_actuals(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Internal transfers must not inflate actual spending."""
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=8, year=2025)
        )

        # Regular expense
        await _make_expense(session, acc_id, cat_id, Decimal("100.00"), datetime.date(2025, 8, 1))

        # Internal transfer with EXPENSE type — should be excluded
        await TransactionService(session).create(
            TransactionCreate(
                account_id=acc_id,
                category_id=None,
                amount=Decimal("999.00"),
                type=TransactionType.TRANSFER,
                transfer_direction=TransferDirection.OUT,
                date=datetime.date(2025, 8, 15),
                is_internal_transfer=True,
            )
        )

        result = await svc.range_summary(datetime.date(2025, 8, 1), datetime.date(2025, 8, 31))
        assert result[0].actual_amount == Decimal("100.00")


# ── list_for_year ───────────────────────────────────────────────────────────────


class TestListForYear:
    async def test_list_for_year_returns_only_that_year(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session)
        # Budgets in 2024 and 2025
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=6, year=2024)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("200.00"), month=3, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("300.00"), month=9, year=2025)
        )

        result = await svc.list_for_year(2025)
        assert len(result) == 2
        assert all(b.year == 2025 for b in result)

    async def test_list_for_year_empty_when_no_budgets(self, svc: BudgetService):
        result = await svc.list_for_year(2099)
        assert result == []

    async def test_list_for_year_ordered_by_month(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=12, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=1, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=6, year=2025)
        )

        result = await svc.list_for_year(2025)
        months = [b.month for b in result]
        assert months == sorted(months)


# ── list filtered by year + month ──────────────────────────────────────────────


class TestListFiltered:
    async def test_list_filtered_by_year_and_month_returns_only_that_month(
        self, svc: BudgetService, session: AsyncSession
    ):
        cat_id = await _make_category(session, name="Utilities")
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("100.00"), month=1, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("200.00"), month=2, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("300.00"), month=1, year=2026)
        )

        result = await svc.list(month=1, year=2025)
        assert len(result) == 1
        assert result[0].month == 1
        assert result[0].year == 2025

    async def test_list_no_filter_returns_all(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session, name="Transport")
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("50.00"), month=1, year=2025)
        )
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("50.00"), month=2, year=2025)
        )

        result = await svc.list()
        assert len(result) == 2

    async def test_list_filtered_empty_when_no_match(self, svc: BudgetService):
        result = await svc.list(month=7, year=2099)
        assert result == []


# ── realization_for_month ─────────────────────────────────────────────────────


class TestRealizationForMonth:
    async def test_empty_month_returns_empty_list(self, svc: BudgetService):
        result = await svc.realization_for_month(2025, 6)
        assert result == []

    async def test_on_track_row_current_month(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session, name="Food")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("1000.00"), month=4, year=2026)
        )
        # 15 / 30 = 50% elapsed, spent 300 / 1000 = 30% used → on-track
        await _make_expense(session, acc_id, cat_id, Decimal("300.00"), datetime.date(2026, 4, 10))

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        assert len(result) == 1
        row = result[0]
        assert row.category_name == "Food"
        assert row.planned == Decimal("1000.00")
        assert row.actual == Decimal("300.00")
        assert row.remaining == Decimal("700.00")
        assert row.elapsed_pct == pytest.approx(50.0)
        assert row.used_pct == pytest.approx(30.0)
        assert row.status.value == "on_track"

    async def test_warning_row(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session, name="Dining")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("1000.00"), month=4, year=2026)
        )
        # 30% elapsed, used 80% → well over elapsed+5, still under 100 → warning
        await _make_expense(session, acc_id, cat_id, Decimal("800.00"), datetime.date(2026, 4, 5))

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 9))
        assert len(result) == 1
        assert result[0].status.value == "warning"

    async def test_over_row(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session, name="Shopping")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=4, year=2026)
        )
        await _make_expense(session, acc_id, cat_id, Decimal("750.00"), datetime.date(2026, 4, 3))

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        assert len(result) == 1
        row = result[0]
        assert row.status.value == "over"
        assert row.used_pct == pytest.approx(150.0)
        assert row.remaining == Decimal("-250.00")

    async def test_past_month_elapsed_is_100(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=2, year=2026)
        )
        await _make_expense(session, acc_id, cat_id, Decimal("400.00"), datetime.date(2026, 2, 10))

        result = await svc.realization_for_month(2026, 2, today=datetime.date(2026, 4, 15))
        assert result[0].elapsed_pct == pytest.approx(100.0)
        # used 80% < elapsed 100% + 5 → on_track (finished under budget)
        assert result[0].status.value == "on_track"

    async def test_future_month_elapsed_is_0(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("500.00"), month=8, year=2026)
        )

        result = await svc.realization_for_month(2026, 8, today=datetime.date(2026, 4, 15))
        assert result[0].elapsed_pct == pytest.approx(0.0)
        assert result[0].used_pct == pytest.approx(0.0)
        assert result[0].status.value == "on_track"

    async def test_rows_sorted_worst_first(self, svc: BudgetService, session: AsyncSession):
        food = await _make_category(session, name="Food")
        dining = await _make_category(session, name="Dining")
        shopping = await _make_category(session, name="Shopping")
        acc_id = await _make_account(session)

        await svc.create(
            BudgetCreate(category_id=food, amount=Decimal("1000.00"), month=4, year=2026)
        )
        await svc.create(
            BudgetCreate(category_id=dining, amount=Decimal("1000.00"), month=4, year=2026)
        )
        await svc.create(
            BudgetCreate(category_id=shopping, amount=Decimal("1000.00"), month=4, year=2026)
        )

        # Food: on-track (300), Dining: warning (800), Shopping: over (1200)
        d = datetime.date(2026, 4, 5)
        await _make_expense(session, acc_id, food, Decimal("300.00"), d)
        await _make_expense(session, acc_id, dining, Decimal("800.00"), d)
        await _make_expense(session, acc_id, shopping, Decimal("1200.00"), d)

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        names = [r.category_name for r in result]
        assert names == ["Shopping", "Dining", "Food"]

    async def test_unbudgeted_spending_appears_with_planned_zero(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Expense in a category with no budget entry still surfaces — used_pct = inf → over."""
        cat_id = await _make_category(session, name="Surprises")
        acc_id = await _make_account(session)
        await _make_expense(session, acc_id, cat_id, Decimal("50.00"), datetime.date(2026, 4, 10))

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        assert len(result) == 1
        assert result[0].planned == Decimal("0")
        assert result[0].actual == Decimal("50.00")
        assert result[0].status.value == "over"

    async def test_parent_name_populated_when_category_has_parent(
        self, svc: BudgetService, session: AsyncSession
    ):
        parent = await CategoryService(session).create(
            CategoryCreate(name="Living", type=CategoryType.EXPENSE)
        )
        child = await CategoryService(session).create(
            CategoryCreate(name="Rent", type=CategoryType.EXPENSE, parent_id=parent.id)
        )
        await svc.create(
            BudgetCreate(category_id=child.id, amount=Decimal("2000.00"), month=4, year=2026)
        )

        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        assert len(result) == 1
        assert result[0].category_name == "Rent"
        assert result[0].parent_id == parent.id
        assert result[0].parent_name == "Living"

    async def test_internal_transfers_excluded(self, svc: BudgetService, session: AsyncSession):
        cat_id = await _make_category(session)
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=cat_id, amount=Decimal("1000.00"), month=4, year=2026)
        )
        # A transfer that still carries a category, as an old row may: stored
        # directly, since a new transfer takes no category (KAL-TXN-025).
        TransactionService(session).stage_bulk(
            [
                TransactionCreate(
                    account_id=acc_id,
                    category_id=cat_id,
                    amount=Decimal("500.00"),
                    type=TransactionType.TRANSFER,
                    transfer_direction=TransferDirection.OUT,
                    date=datetime.date(2026, 4, 10),
                    is_internal_transfer=True,
                )
            ]
        )
        await session.commit()
        result = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 15))
        assert result[0].actual == Decimal("0")


# ── annual plan grid helpers ──────────────────────────────────────────────────


class TestUniformMonthlyAmount:
    def test_returns_amount_when_all_months_match(self) -> None:
        budget_map = {(1, month): Decimal("100.00") for month in range(1, 13)}
        assert uniform_monthly_amount(budget_map, 1) == Decimal("100.00")

    def test_returns_none_when_months_differ(self) -> None:
        budget_map = {(1, month): Decimal("100.00") for month in range(1, 13)}
        budget_map[(1, 2)] = Decimal("200.00")
        assert uniform_monthly_amount(budget_map, 1) is None

    def test_returns_none_when_any_month_missing(self) -> None:
        budget_map = {(1, 1): Decimal("100.00")}
        assert uniform_monthly_amount(budget_map, 1) is None


class TestCategoryYearlyTotal:
    def test_sums_all_months(self) -> None:
        budget_map = {
            (3, 1): Decimal("10.00"),
            (3, 6): Decimal("20.00"),
            (3, 12): Decimal("30.00"),
        }
        assert category_yearly_total(budget_map, 3) == Decimal("60.00")


class TestPerMonthFromYearlyTotal:
    def test_divides_and_rounds(self) -> None:
        assert split_yearly_total(Decimal("1200.00")) == (Decimal("100.00"),) * 12
        assert split_yearly_total(Decimal("1000.00"))[0] == Decimal("83.33")

    def test_no_month_falls_below_zero(self) -> None:
        """Covers: KAL-BUD-023 — every total from 0.01 to 30.00 adds up, none below 0."""
        for cents in range(1, 3001):
            total = Decimal(cents) / 100
            months = split_yearly_total(total)
            assert sum(months) == total
            assert min(months) >= 0
            assert cents < 12 or min(months) > 0


class TestBuildCategoryPlanRow:
    def test_marks_over_budget_when_actual_exceeds_planned(self) -> None:
        budget_map = {(5, month): Decimal("100.00") for month in range(1, 13)}
        budget_map[(5, 7)] = Decimal("150.00")
        actual_map = {(5, 7): Decimal("160.00")}

        row = build_category_plan_row(
            category_id=5,
            name="Food",
            parent_id=None,
            is_child=False,
            budget_map=budget_map,
            actual_map=actual_map,
        )

        assert row.uniform_monthly is None
        assert row.has_any_plan is True
        assert row.months[6].is_override is False
        assert row.months[6].is_over_budget is True
        assert row.total_planned == Decimal("1250.00")
        assert row.total_actual == Decimal("160.00")


class TestYearPlanSliceMonthOverTotals:
    def test_a_month_is_over_only_above_a_plan(self) -> None:
        zero = Decimal("0")
        planned = (Decimal("500"), Decimal("500"), zero) + (zero,) * 9
        actual = (Decimal("600"), Decimal("500"), Decimal("80")) + (zero,) * 9
        slice_ = YearPlanSlice(
            year=2026,
            budget_map={},
            rows=(),
            month_planned_totals=planned,
            month_actual_totals=actual,
            grand_planned=Decimal("1000"),
            grand_actual=Decimal("1180"),
        )

        # Above the plan; level with it; spending with nothing planned.
        assert slice_.month_over_totals[:3] == (True, False, False)
        assert len(slice_.month_over_totals) == 12


class TestBuildAnnualPlanGrid:
    async def test_single_year_totals(self, session: AsyncSession) -> None:
        parent = await CategoryService(session).create(
            CategoryCreate(name="Living", type=CategoryType.EXPENSE)
        )
        child = await CategoryService(session).create(
            CategoryCreate(name="Rent", type=CategoryType.EXPENSE, parent_id=parent.id)
        )
        svc = BudgetService(session)
        await svc.upsert(
            BudgetCreate(category_id=child.id, amount=Decimal("1000.00"), month=1, year=2025)
        )
        await svc.upsert(
            BudgetCreate(category_id=child.id, amount=Decimal("1000.00"), month=2, year=2025)
        )

        grid = await svc.load_annual_plan_grid([2025])

        assert grid.edit_year == 2025
        assert grid.reference_years == ()
        slice_ = grid.year_slice
        assert slice_.grand_planned == Decimal("2000.00")
        assert len(slice_.rows) == 2
        assert slice_.rows[0].name == "Living"
        assert slice_.rows[1].name == "Rent"
        assert slice_.rows[1].is_child is True

    async def test_january_shows_previous_december_actual(self, session: AsyncSession) -> None:
        """Covers: KAL-CMP-001

        January's previous month is December of the year before, which the
        twelve columns of the edited year cannot hold.
        """
        cat_id = await _make_category(session, name="Food")
        acc_id = await _make_account(session)
        await _make_expense(session, acc_id, cat_id, Decimal("420.00"), datetime.date(2025, 12, 14))
        await _make_expense(session, acc_id, cat_id, Decimal("380.00"), datetime.date(2026, 1, 10))

        grid = await BudgetService(session).load_annual_plan_grid([2026])

        row = grid.year_slice.rows[0]
        assert row.prev_december_actual == Decimal("420.00")
        assert row.months[0].actual == Decimal("380.00")
        assert row.show_actual_row is True
        assert grid.year_slice.prev_december_actual_total == Decimal("420.00")

    async def test_previous_december_alone_shows_the_actual_row(
        self, session: AsyncSession
    ) -> None:
        """Covers: KAL-CMP-001"""
        cat_id = await _make_category(session, name="Food")
        acc_id = await _make_account(session)
        await _make_expense(session, acc_id, cat_id, Decimal("420.00"), datetime.date(2025, 12, 14))

        grid = await BudgetService(session).load_annual_plan_grid([2026])

        assert grid.year_slice.rows[0].show_actual_row is True

    async def test_past_years_become_reference_rows_of_the_edited_year(
        self, session: AsyncSession
    ) -> None:
        """Covers: KAL-CMP-002

        Budgets and transactions exist for July 2024 and July 2025; planning
        July 2026 shows both Julys' actuals per category, while the edited
        year stays 2026 with its own plan.
        """
        cat_id = await _make_category(session, name="Food")
        acc_id = await _make_account(session)
        svc = BudgetService(session)
        for year in (2024, 2025):
            await svc.upsert(
                BudgetCreate(category_id=cat_id, amount=Decimal("300.00"), month=7, year=year)
            )
        await _make_expense(session, acc_id, cat_id, Decimal("310.00"), datetime.date(2024, 7, 5))
        await _make_expense(session, acc_id, cat_id, Decimal("355.00"), datetime.date(2025, 7, 5))
        await svc.upsert(
            BudgetCreate(category_id=cat_id, amount=Decimal("380.00"), month=7, year=2026)
        )

        grid = await svc.load_annual_plan_grid([2025, 2024, 2026])

        assert grid.edit_year == 2026
        assert grid.reference_years == (2024, 2025)
        row = grid.year_slice.rows[0]
        assert row.months[6].planned == Decimal("380.00")
        assert [ref.year for ref in row.references] == [2024, 2025]
        assert row.references[0].actuals[6] == Decimal("310.00")
        assert row.references[1].actuals[6] == Decimal("355.00")
        assert row.references[1].total == Decimal("355.00")

    async def test_a_reference_year_without_spending_adds_no_row(
        self, session: AsyncSession
    ) -> None:
        """Covers: KAL-CMP-002"""
        await _make_category(session, name="Food")

        grid = await BudgetService(session).load_annual_plan_grid([2024, 2026])

        assert grid.reference_years == (2024,)
        assert grid.year_slice.rows[0].references == ()


class TestSplitPlanYears:
    def test_latest_year_is_edited(self) -> None:
        assert split_plan_years({2026, 2024, 2025}) == (2026, (2024, 2025))

    def test_no_year_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            split_plan_years([])


class TestDateRangeHelpers:
    def test_this_month_range(self):
        today = datetime.date(2026, 7, 15)
        start, end = date_range_for_key("this_month", today=today)
        assert start == datetime.date(2026, 7, 1)
        assert end == datetime.date(2026, 7, 31)

    def test_last_30_days_range(self):
        today = datetime.date(2026, 7, 15)
        start, end = date_range_for_key("last_30_days", today=today)
        assert start == datetime.date(2026, 6, 15)
        assert end == today

    def test_format_date_range_label(self):
        label = format_date_range_label("this_month", today=datetime.date(2026, 7, 15))
        assert label == "01 Jul 2026 – 31 Jul 2026"


# ── Split-aware aggregation (KAL-SPL-003) ─────────────────────────────────────


class TestSplitAwareAggregation:
    async def test_range_summary_attributes_split_lines_to_categories(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Covers: KAL-SPL-003"""
        groceries_id = await _make_category(session, "Groceries")
        alcohol_id = await _make_category(session, "Alcohol")
        acc_id = await _make_account(session)

        await TransactionService(session).create(
            TransactionCreate(
                account_id=acc_id,
                amount=Decimal("214.50"),
                type=TransactionType.EXPENSE,
                date=datetime.date(2025, 6, 15),
                description="Lidl",
                is_split=True,
                splits=[
                    TransactionSplitCreate(category_id=groceries_id, amount=Decimal("180.00")),
                    TransactionSplitCreate(category_id=alcohol_id, amount=Decimal("34.50")),
                ],
            )
        )

        result = await svc.range_summary(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        by_cat = {row.category_id: row.actual_amount for row in result}

        assert by_cat[groceries_id] == Decimal("180.00")
        assert by_cat[alcohol_id] == Decimal("34.50")

    async def test_realization_for_month_uses_split_line_amounts(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Covers: KAL-SPL-003"""
        groceries_id = await _make_category(session, "Groceries")
        alcohol_id = await _make_category(session, "Alcohol")
        acc_id = await _make_account(session)

        await svc.create(
            BudgetCreate(category_id=alcohol_id, amount=Decimal("100.00"), month=6, year=2025)
        )
        await TransactionService(session).create(
            TransactionCreate(
                account_id=acc_id,
                amount=Decimal("214.50"),
                type=TransactionType.EXPENSE,
                date=datetime.date(2025, 6, 10),
                description="Lidl",
                is_split=True,
                splits=[
                    TransactionSplitCreate(category_id=groceries_id, amount=Decimal("180.00")),
                    TransactionSplitCreate(category_id=alcohol_id, amount=Decimal("34.50")),
                ],
            )
        )

        rows = await svc.realization_for_month(2025, 6, today=datetime.date(2025, 6, 30))
        by_cat = {row.category_id: row.actual for row in rows}

        assert by_cat.get(groceries_id) == Decimal("180.00")
        assert by_cat.get(alcohol_id) == Decimal("34.50")


class TestRealizationNoteWiring:
    async def test_the_month_schedule_reaches_the_row(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Covers: KAL-BUD-012 — the row carries the note, not just the service.

        The pure rule is tested below; this is the wiring that feeds it — the
        planned occurrence has to be found, matched to its category, and
        filtered to expenses.
        """
        rent_id = await _make_category(session, "Rent")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=rent_id, amount=Decimal("2000.00"), month=4, year=2026)
        )
        await PlannedTransactionService(session).create(
            PlannedTransactionCreate(
                name="Rent",
                amount=Decimal("2000.00"),
                type=TransactionType.EXPENSE,
                account_id=acc_id,
                category_id=rent_id,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2026, 4, 1),
            )
        )
        await TransactionService(session).create(
            TransactionCreate(
                account_id=acc_id,
                category_id=rent_id,
                amount=Decimal("2000.00"),
                type=TransactionType.EXPENSE,
                date=datetime.date(2026, 4, 1),
                description="Rent",
            )
        )

        rows = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 2))
        row = next(r for r in rows if r.category_id == rent_id)

        assert row.note == RealizationNote(
            RealizationNoteKind.PAID_IN_FULL, datetime.date(2026, 4, 1), Decimal("2000.00")
        )

    async def test_a_posted_rent_still_carries_its_note(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Covers: KAL-BUD-012 — the path a real ledger takes.

        The rent plan is *posted*, which is how the actual gets there at all.
        The occurrence is then no longer outstanding, and the note has to
        survive that — otherwise the explanation vanishes exactly when the
        row starts needing it. The bar is full against a month that is two
        days old, so the row reads WARNING; what it must not read is OVER.
        """
        rent_id = await _make_category(session, "Rent")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=rent_id, amount=Decimal("2000.00"), month=4, year=2026)
        )
        planned_svc = PlannedTransactionService(session)
        plan = await planned_svc.create(
            PlannedTransactionCreate(
                name="Rent",
                amount=Decimal("2000.00"),
                type=TransactionType.EXPENSE,
                account_id=acc_id,
                category_id=rent_id,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2026, 4, 1),
            )
        )
        await planned_svc.post_occurrence(plan.id, datetime.date(2026, 4, 1))

        rows = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 4, 2))
        row = next(r for r in rows if r.category_id == rent_id)

        assert row.actual == Decimal("2000.00")
        assert row.note == RealizationNote(
            RealizationNoteKind.PAID_IN_FULL, datetime.date(2026, 4, 1), Decimal("2000.00")
        )
        assert row.status is RealizationStatus.WARNING

    async def test_a_finished_month_has_nothing_left_to_expect(
        self, svc: BudgetService, session: AsyncSession
    ):
        """Covers: KAL-BUD-012 — a note explains pace, and a past month has none."""
        rent_id = await _make_category(session, "Rent")
        acc_id = await _make_account(session)
        await svc.create(
            BudgetCreate(category_id=rent_id, amount=Decimal("2000.00"), month=4, year=2026)
        )
        await PlannedTransactionService(session).create(
            PlannedTransactionCreate(
                name="Rent",
                amount=Decimal("2000.00"),
                type=TransactionType.EXPENSE,
                account_id=acc_id,
                category_id=rent_id,
                frequency=RecurrenceFrequency.MONTHLY,
                start_date=datetime.date(2026, 4, 1),
            )
        )
        await TransactionService(session).create(
            TransactionCreate(
                account_id=acc_id,
                category_id=rent_id,
                amount=Decimal("2000.00"),
                type=TransactionType.EXPENSE,
                date=datetime.date(2026, 4, 1),
                description="Rent",
            )
        )

        rows = await svc.realization_for_month(2026, 4, today=datetime.date(2026, 6, 1))

        assert next(r for r in rows if r.category_id == rent_id).note is None


# ── realization_note ──────────────────────────────────────────────────────────


class TestRealizationNote:
    """The pure rule behind the line under a pace bar.

    Covers: KAL-BUD-012 — a bar that is full on the 2nd of the month is an
    overspend or a rent payment, and only the schedule knows which.
    """

    def test_a_single_occurrence_covering_the_budget_is_paid_in_full(self):
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("2000.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 2),
        )

        assert note == RealizationNote(
            RealizationNoteKind.PAID_IN_FULL, datetime.date(2026, 4, 1), Decimal("2000.00")
        )

    def test_two_occurrences_explain_nothing(self):
        # Half the budget arriving twice is a spending pattern, not a bill.
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("1000.00"), posted=False),
                ScheduledExpense(datetime.date(2026, 4, 15), Decimal("1000.00"), posted=False),
            ],
            today=datetime.date(2026, 4, 20),
        )

        assert note is None

    def test_an_occurrence_smaller_than_the_budget_explains_nothing(self):
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("300.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 20),
        )

        assert note is None

    def test_a_bill_bigger_than_the_budget_is_an_overspend(self):
        # Rent of 2 000 against a budget of 1 900: the bar is over, and a line
        # saying "as expected" under it would be reassurance for an overspend.
        note = realization_note(
            planned=Decimal("1900.00"),
            actual=Decimal("2000.00"),
            used_pct=105.26,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("2000.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 2),
        )

        assert note is None

    def test_a_bill_larger_than_the_budget_was_not_paid_in_full(self):
        # 2 100 due, 2 000 spent: the budget is used up, the bill is not paid.
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("2100.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 2),
        )

        assert note is None

    def test_a_bill_due_today_and_unpaid_is_still_upcoming(self):
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("0.00"),
            used_pct=0.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 12), Decimal("284.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 12),
        )

        assert note == RealizationNote(
            RealizationNoteKind.PLANNED_ON, datetime.date(2026, 4, 12), Decimal("284.00")
        )

    def test_a_bill_not_yet_due_has_not_been_paid(self):
        # 2 000 of groceries by the 10th, against a 2 000 bill due on the 25th:
        # the money that went out is not that bill.
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 25), Decimal("2000.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 10),
        )

        assert note is None

    def test_spending_on_top_of_the_bill_is_not_as_expected(self):
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("3000.00"),
            used_pct=150.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("2000.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 10),
        )

        assert note is None

    def test_a_posted_bill_still_explains_the_row(self):
        # The realistic path: the rent plan was posted, which is *how* the
        # actual got there. Booking it must not erase the reason for it.
        note = realization_note(
            planned=Decimal("2000.00"),
            actual=Decimal("2000.00"),
            used_pct=100.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 1), Decimal("2000.00"), posted=True)
            ],
            today=datetime.date(2026, 4, 2),
        )

        assert note == RealizationNote(
            RealizationNoteKind.PAID_IN_FULL, datetime.date(2026, 4, 1), Decimal("2000.00")
        )

    def test_a_posted_occurrence_is_not_still_to_come(self):
        # It is already in the actuals; naming it would count it twice.
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("284.00"),
            used_pct=71.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 12), Decimal("284.00"), posted=True)
            ],
            today=datetime.date(2026, 4, 3),
        )

        assert note is None

    def test_money_scheduled_later_this_month_is_named(self):
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("0.00"),
            used_pct=0.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 12), Decimal("284.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 3),
        )

        assert note == RealizationNote(
            RealizationNoteKind.PLANNED_ON, datetime.date(2026, 4, 12), Decimal("284.00")
        )

    def test_the_nearest_upcoming_occurrence_wins(self):
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("0.00"),
            used_pct=0.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 25), Decimal("100.00"), posted=False),
                ScheduledExpense(datetime.date(2026, 4, 12), Decimal("284.00"), posted=False),
            ],
            today=datetime.date(2026, 4, 3),
        )

        assert note is not None
        assert note.date == datetime.date(2026, 4, 12)

    def test_an_occurrence_already_past_is_not_upcoming(self):
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("50.00"),
            used_pct=12.5,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 2), Decimal("50.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 20),
        )

        assert note is None

    def test_an_overspent_row_is_not_told_what_is_still_coming(self):
        # The bar is already past 100%: "284,00 planned for the 12th" would
        # read as reassurance, which is the opposite of the truth.
        note = realization_note(
            planned=Decimal("400.00"),
            actual=Decimal("460.00"),
            used_pct=115.0,
            occurrences=[
                ScheduledExpense(datetime.date(2026, 4, 12), Decimal("284.00"), posted=False)
            ],
            today=datetime.date(2026, 4, 3),
        )

        assert note is None

    def test_nothing_scheduled_says_nothing(self):
        assert (
            realization_note(
                planned=Decimal("400.00"),
                actual=Decimal("460.00"),
                used_pct=115.0,
                occurrences=[],
                today=datetime.date(2026, 4, 3),
            )
            is None
        )


def _realization(planned: str, actual: str, *, elapsed: float = 50.0) -> CategoryRealization:
    used = float(Decimal(actual) / Decimal(planned) * 100) if Decimal(planned) else 0.0
    return CategoryRealization(
        category_id=1,
        category_name="Zywnosc",
        parent_id=None,
        parent_name=None,
        planned=Decimal(planned),
        actual=Decimal(actual),
        elapsed_pct=elapsed,
        used_pct=used,
    )


class TestRealizationTotals:
    """The four figures artboard `2b` opens and closes the table with.

    Opens *and* closes: the stat cards at the top and the Total row at the
    foot say the same four things, and they were each summing the rows
    themselves, in the view, where nothing could compare them.
    """

    def test_it_adds_the_rows_up(self) -> None:
        totals = RealizationTotals.of(
            [_realization("800.00", "40.00"), _realization("2000.00", "2000.00")]
        )
        assert totals.planned == Decimal("2800.00")
        assert totals.actual == Decimal("2040.00")
        assert totals.remaining == Decimal("760.00")
        assert totals.rows == 2

    def test_remaining_goes_negative_on_an_overspent_month(self) -> None:
        totals = RealizationTotals.of([_realization("300.00", "410.00")])
        assert totals.remaining == Decimal("-110.00")

    def test_used_is_the_share_of_the_plan_that_is_spent(self) -> None:
        totals = RealizationTotals.of([_realization("800.00", "40.00")])
        assert totals.used_pct == pytest.approx(5.0)

    def test_a_month_with_no_plan_has_used_none_of_it(self) -> None:
        # Rather than a division by zero, which is what the two copies of
        # this sum each had to remember not to do.
        totals = RealizationTotals.of([_realization("0.00", "120.00")])
        assert totals.used_pct == 0.0

    def test_it_counts_the_rows_that_are_over(self) -> None:
        totals = RealizationTotals.of(
            [
                _realization("300.00", "410.00"),
                _realization("800.00", "40.00"),
                _realization("100.00", "250.00"),
            ]
        )
        assert totals.over == 2
        assert totals.rows == 3

    def test_a_month_with_no_rows_at_all(self) -> None:
        totals = RealizationTotals.of([])
        assert totals.planned == Decimal("0")
        assert totals.actual == Decimal("0")
        assert totals.remaining == Decimal("0")
        assert totals.used_pct == 0.0
        assert totals.over == 0
        assert totals.rows == 0


class TestCopyForwardIsOneBulkUpsert:
    """``copy_forward`` writes through one ``bulk_upsert`` call (one statement, one commit)."""

    async def test_one_bulk_upsert_call_and_the_same_count(
        self, svc: BudgetService, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        food = await _make_category(session, "Food")
        rent = await _make_category(session, "Rent")
        fun = await _make_category(session, "Fun")
        for cat, amount in ((food, "1200.00"), (rent, "2000.00"), (fun, "300.00")):
            await svc.upsert(
                BudgetCreate(category_id=cat, amount=Decimal(amount), month=4, year=2026)
            )
        await svc.upsert(
            BudgetCreate(category_id=fun, amount=Decimal("250.00"), month=5, year=2026)
        )

        calls: list[list[BudgetCreate]] = []
        real = svc.bulk_upsert

        async def spy(entries: list[BudgetCreate]) -> int:
            calls.append(list(entries))
            return await real(entries)

        monkeypatch.setattr(svc, "bulk_upsert", spy)
        written = await svc.copy_forward(2026, 4, 2026, 5)

        assert written == 2
        assert len(calls) == 1
        assert sorted(e.category_id for e in calls[0]) == sorted([food, rent])
        may = {b.category_id: b.amount for b in await svc.list_for_month(2026, 5)}
        assert may == {food: Decimal("1200.00"), rent: Decimal("2000.00"), fun: Decimal("250.00")}

    async def test_unknown_category_in_bulk_upsert_writes_nothing(
        self, svc: BudgetService, session: AsyncSession
    ) -> None:
        food = await _make_category(session, "Food")
        with pytest.raises(ValidationError) as exc:
            await svc.bulk_upsert(
                [
                    BudgetCreate(category_id=food, amount=Decimal("1.00"), month=6, year=2026),
                    BudgetCreate(category_id=999999, amount=Decimal("1.00"), month=6, year=2026),
                ]
            )
        assert exc.value.code == "unknown_category"
        assert await svc.list_for_month(2026, 6) == []


# The budget month of a day (moved here from views/settings/user_prefs.py).


def test_budget_period_calendar_month_when_start_day_is_one() -> None:
    d = datetime.date(2026, 3, 15)
    assert budget_period_for_date(d, start_day=1) == (2026, 3)


def test_budget_period_rolls_back_before_start_day() -> None:
    d = datetime.date(2026, 3, 10)
    assert budget_period_for_date(d, start_day=15) == (2026, 2)


def test_budget_period_january_rolls_to_previous_year() -> None:
    d = datetime.date(2026, 1, 5)
    assert budget_period_for_date(d, start_day=10) == (2025, 12)


def test_budget_period_on_start_day_uses_current_month() -> None:
    d = datetime.date(2026, 4, 15)
    assert budget_period_for_date(d, start_day=15) == (2026, 4)
