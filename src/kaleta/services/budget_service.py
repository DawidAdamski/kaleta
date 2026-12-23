# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import builtins
import calendar
import datetime
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from sqlalchemy import delete, extract, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.exceptions import NotFoundError, ValidationError
from kaleta.models.budget import Budget
from kaleta.models.category import Category, CategoryType
from kaleta.models.transaction import TransactionType
from kaleta.schemas.budget import (
    BudgetCreate,
    BudgetUpdate,
)
from kaleta.schemas.budget import (
    RealizationNoteKind as RealizationNoteKind,  # re-exported for views and tests
)
from kaleta.schemas.budget import (
    RealizationStatus as RealizationStatus,  # re-exported for views and tests
)
from kaleta.services.categorised_flows import categorised_flows_selectable
from kaleta.services.loan_links import loan_linked_transaction_ids
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.text_order import text_key

REALIZATION_WARNING_THRESHOLD_PCT: float = 5.0
MONTHS_PER_YEAR = 12


def date_range_for_key(
    key: str, *, today: datetime.date | None = None
) -> tuple[datetime.date, datetime.date]:
    """Return inclusive start/end dates for a preset range key."""
    ref = today or datetime.date.today()

    if key == "this_month":
        last_day = calendar.monthrange(ref.year, ref.month)[1]
        return datetime.date(ref.year, ref.month, 1), datetime.date(ref.year, ref.month, last_day)

    if key == "last_month":
        first_this = datetime.date(ref.year, ref.month, 1)
        end = first_this - datetime.timedelta(days=1)
        last_day = calendar.monthrange(end.year, end.month)[1]
        return datetime.date(end.year, end.month, 1), datetime.date(end.year, end.month, last_day)

    if key == "this_quarter":
        q_start_month = ((ref.month - 1) // 3) * 3 + 1
        q_end_month = q_start_month + 2
        last_day = calendar.monthrange(ref.year, q_end_month)[1]
        return datetime.date(ref.year, q_start_month, 1), datetime.date(
            ref.year, q_end_month, last_day
        )

    if key == "last_quarter":
        q_start_month = ((ref.month - 1) // 3) * 3 + 1
        if q_start_month == 1:
            return datetime.date(ref.year - 1, 10, 1), datetime.date(ref.year - 1, 12, 31)
        prev_end_month = q_start_month - 1
        prev_start_month = prev_end_month - 2
        last_day = calendar.monthrange(ref.year, prev_end_month)[1]
        return datetime.date(ref.year, prev_start_month, 1), datetime.date(
            ref.year, prev_end_month, last_day
        )

    if key == "this_year":
        return datetime.date(ref.year, 1, 1), datetime.date(ref.year, 12, 31)

    if key == "last_year":
        return datetime.date(ref.year - 1, 1, 1), datetime.date(ref.year - 1, 12, 31)

    if key == "last_30_days":
        return ref - datetime.timedelta(days=30), ref

    if key == "last_60_days":
        return ref - datetime.timedelta(days=60), ref

    if key == "last_90_days":
        return ref - datetime.timedelta(days=90), ref

    if key == "last_5_years":
        return datetime.date(ref.year - 5, ref.month, ref.day), ref

    last_day = calendar.monthrange(ref.year, ref.month)[1]
    return datetime.date(ref.year, ref.month, 1), datetime.date(ref.year, ref.month, last_day)


def format_date_range_label(key: str, *, today: datetime.date | None = None) -> str:
    """Human-readable label for a preset range key."""
    start, end = date_range_for_key(key, today=today)
    return f"{start.strftime('%d %b %Y')} – {end.strftime('%d %b %Y')}"


def budgets_to_map(budgets: builtins.list[Budget]) -> dict[tuple[int, int], Decimal]:
    """Return ``{(category_id, month): amount}`` from budget rows."""
    return {(b.category_id, b.month): b.amount for b in budgets}


def uniform_monthly_amount(
    budget_map: dict[tuple[int, int], Decimal], category_id: int
) -> Decimal | None:
    """Return the uniform monthly amount when all 12 months match, else ``None``."""
    amounts = [budget_map.get((category_id, month)) for month in range(1, MONTHS_PER_YEAR + 1)]
    if all(amount is not None for amount in amounts) and len(set(amounts)) == 1:
        return amounts[0]
    return None


def category_yearly_total(budget_map: dict[tuple[int, int], Decimal], category_id: int) -> Decimal:
    """Sum planned amounts for a category across all months in the map."""
    return sum(
        (
            budget_map.get((category_id, month), Decimal("0"))
            for month in range(1, MONTHS_PER_YEAR + 1)
        ),
        Decimal("0"),
    )


_CENT = Decimal("0.01")
#: The months a yearly total's rounding remainder goes to, a cent at a time.
_REMAINDER_MONTHS = (12, 11, 10)
#: The day a budget month starts on when Settings has none.
DEFAULT_MONTH_START_DAY = 1
#: The years the Plan tab offers a chip for, around today's: four back, one ahead.
PLAN_CHIP_YEARS_BACK = 4
PLAN_CHIP_YEARS_AHEAD = 1


def split_yearly_total(total: Decimal) -> tuple[Decimal, ...]:
    """A yearly total as twelve months that add up to it exactly.

    Each month is the twelfth rounded half up to the cent; what that leaves over is
    spread over December, November and October, a cent at a time. 1000.00 is nine
    months of 83.33, two of 83.34 (October, November) and December at 83.35.

    A small total can leave a month at zero or below that way (0.18: twelve of 0.02
    is 0.24, and taking six cents off three months leaves them at 0.00). Then the
    twelfth is rounded down instead and the cents over it go to December, November
    and so on, one each: never below zero, and above it from 0.12 up. Zero or less
    is twelve zeros.
    """
    if total <= 0:
        return (Decimal("0.00"),) * MONTHS_PER_YEAR
    base = (total / MONTHS_PER_YEAR).quantize(_CENT, rounding=ROUND_HALF_UP)
    months = dict.fromkeys(range(1, MONTHS_PER_YEAR + 1), base)
    cents = int(((total - base * MONTHS_PER_YEAR) / _CENT).to_integral_value())
    step = _CENT if cents > 0 else -_CENT
    for index in range(abs(cents)):
        months[_REMAINDER_MONTHS[index % len(_REMAINDER_MONTHS)]] += step
    if min(months.values()) <= 0:
        base = (total / MONTHS_PER_YEAR).quantize(_CENT, rounding=ROUND_DOWN)
        months = dict.fromkeys(range(1, MONTHS_PER_YEAR + 1), base)
        cents = int(((total - base * MONTHS_PER_YEAR) / _CENT).to_integral_value())
        for month in range(MONTHS_PER_YEAR, MONTHS_PER_YEAR - cents, -1):
            months[month] += _CENT
    return tuple(months[month] for month in range(1, MONTHS_PER_YEAR + 1))


def previous_month(year: int, month: int) -> tuple[int, int]:
    """The month before; January's is December of the year before."""
    return (year - 1, MONTHS_PER_YEAR) if month == 1 else (year, month - 1)


def copy_target_month(month: int) -> int:
    """Where copy-forward aims by default: the page's month, but never January.

    January's previous month is in the year before, outside the grid being planned.
    """
    return max(month, 2)


def month_start_day(raw: object) -> int:
    """The start day of a budget month as Settings keeps it, between 1 and 28."""
    try:
        day = int(str(raw))
    except ValueError:
        return DEFAULT_MONTH_START_DAY
    return max(1, min(28, day))


def budget_period_for_date(on_date: datetime.date, *, start_day: int) -> tuple[int, int]:
    """The budget month ``on_date`` falls in: before the start day, the month before."""
    clamped = max(1, min(28, start_day))
    if clamped <= 1 or on_date.day >= clamped:
        return on_date.year, on_date.month
    return previous_month(on_date.year, on_date.month)


def period_years(*, today: datetime.date) -> tuple[int, ...]:
    """The years the Budgets page's selector offers: two back and two ahead."""
    return tuple(range(today.year - 2, today.year + 3))


def plan_chip_years(selected: Iterable[int], *, today: datetime.date) -> tuple[int, ...]:
    """The years the Plan tab offers: around today, and every year already chosen."""
    around = range(today.year - PLAN_CHIP_YEARS_BACK, today.year + PLAN_CHIP_YEARS_AHEAD + 1)
    return tuple(sorted(set(around) | set(selected)))


def month_planned_totals(
    budget_map: dict[tuple[int, int], Decimal],
    category_ids: builtins.list[int],
) -> tuple[Decimal, ...]:
    """Return 12 month-column planned totals for the given categories."""
    totals = [Decimal("0")] * MONTHS_PER_YEAR
    for category_id in category_ids:
        for idx, month in enumerate(range(1, MONTHS_PER_YEAR + 1)):
            amount = budget_map.get((category_id, month))
            if amount:
                totals[idx] += amount
    return tuple(totals)


@dataclass
class CategoryBudgetSummary:
    category_id: int
    category_name: str
    budget_amount: Decimal
    actual_amount: Decimal

    @property
    def remaining(self) -> Decimal:
        return self.budget_amount - self.actual_amount

    @property
    def percent_used(self) -> float:
        if self.budget_amount == 0:
            return 0.0
        return float(self.actual_amount / self.budget_amount * 100)

    @property
    def over_budget(self) -> bool:
        return self.actual_amount > self.budget_amount


@dataclass(frozen=True, slots=True)
class MonthBudgets:
    """What the Budgets page's month dialog edits."""

    rows: builtins.list[CategoryBudgetSummary]
    #: Expense categories with no row in the month, ``{id: "Parent → Child"}``.
    available: dict[int, str]


@dataclass(frozen=True, slots=True)
class ScheduledExpense:
    """One planned expense in a month, and whether it has been booked yet."""

    date: datetime.date
    amount: Decimal
    posted: bool


@dataclass(frozen=True, slots=True)
class RealizationNote:
    """One line explaining a row's pace, when the month's schedule can explain it."""

    kind: RealizationNoteKind
    date: datetime.date
    #: The bill this note is about. Required for both kinds: "planned for
    #: 12.09" has to name a figure, and the paid-in-full branch has the same
    #: figure to hand, so a note without one cannot be built at all.
    amount: Decimal


def realization_note(
    *,
    planned: Decimal,
    actual: Decimal,
    used_pct: float,
    occurrences: builtins.list[ScheduledExpense],
    today: datetime.date,
) -> RealizationNote | None:
    """Explain a row's pace from the month's schedule, or say nothing.

    A pace bar compares spending against the calendar, which is the wrong
    comparison twice a month. Rent leaves on the 1st, so a bar that is full
    on the 2nd is not an overspend — it is the only thing that was ever going
    to happen. And a category whose bill falls on the 20th reads as
    underspent all month for no reason at all.

    Only those two cases get a line. Anything else the bar already says.
    """
    if not occurrences:
        return None

    # One occurrence, equal to the budget, already due, and the budget used up
    # exactly. Each clause is a way the line could otherwise be false: a bill
    # dated the 25th has not been paid on the 10th; 2 000 spent against a
    # 2 100 bill is a bill still partly outstanding; and a row that went over
    # — a bill bigger than its budget, or something spent on top of it — is an
    # overspend, not "as expected". Hence equalities and not ranges: one
    # coffee charged to the rent category and the row really is over.
    if planned > 0 and actual == planned and len(occurrences) == 1:
        bill = occurrences[0]
        if bill.amount == planned and bill.date <= today:
            return RealizationNote(RealizationNoteKind.PAID_IN_FULL, bill.date, bill.amount)

    # Still under budget with money scheduled to go out and not yet booked.
    # A posted occurrence is already in the actuals, so naming it as still to
    # come would count the same money twice. Today counts as upcoming: a bill
    # due today and unpaid is the day the line matters most, and the branch
    # above has already taken the paid case.
    if used_pct < 100:
        upcoming = sorted(
            (occ for occ in occurrences if occ.date >= today and not occ.posted),
            key=lambda occ: occ.date,
        )
        if upcoming:
            return RealizationNote(
                RealizationNoteKind.PLANNED_ON, upcoming[0].date, upcoming[0].amount
            )

    return None


@dataclass
class CategoryRealization:
    category_id: int
    category_name: str
    parent_id: int | None
    parent_name: str | None
    planned: Decimal
    actual: Decimal
    elapsed_pct: float
    used_pct: float
    #: Why the pace looks the way it does, when the schedule can say. Named
    #: ``note`` rather than the plan's ``explanation``: the view renders it as
    #: one line, and ``note_text`` / ``note_paid_in_full`` read better than
    #: ``explanation_text`` / ``explanation_paid_in_full``.
    note: RealizationNote | None = None

    @property
    def remaining(self) -> Decimal:
        return self.planned - self.actual

    @property
    def status(self) -> RealizationStatus:
        if self.used_pct > 100:
            return RealizationStatus.OVER
        if self.used_pct > self.elapsed_pct + REALIZATION_WARNING_THRESHOLD_PCT:
            return RealizationStatus.WARNING
        return RealizationStatus.ON_TRACK

    @property
    def pace_delta(self) -> float:
        """used_pct minus elapsed_pct — positive means ahead of pace (worse)."""
        return self.used_pct - self.elapsed_pct


@dataclass(frozen=True, slots=True)
class RealizationTotals:
    """A month's realization added up (artboard `2b`).

    The four stat cards at the top and the Total row at the foot of the
    table are the same four figures, which is the point — the reader should
    not have to scroll past forty categories to learn whether the month is
    inside its plan. They were being summed twice, in the two functions that
    draw them, so the two could have disagreed.
    """

    planned: Decimal
    actual: Decimal
    over: int
    rows: int

    @classmethod
    def of(cls, rows: Sequence[CategoryRealization]) -> RealizationTotals:
        return cls(
            planned=sum((r.planned for r in rows), Decimal("0")),
            actual=sum((r.actual for r in rows), Decimal("0")),
            over=sum(1 for r in rows if r.status is RealizationStatus.OVER),
            rows=len(rows),
        )

    @property
    def remaining(self) -> Decimal:
        return self.planned - self.actual

    @property
    def used_pct(self) -> float:
        """How much of the plan is spent. A month with no plan has used none of it."""
        return float(self.actual / self.planned * 100) if self.planned else 0.0


@dataclass(frozen=True, slots=True)
class PlanMonthCell:
    month: int
    planned: Decimal | None
    actual: Decimal | None
    is_override: bool
    is_over_budget: bool


@dataclass(frozen=True, slots=True)
class PlanReferenceRow:
    """One past year's actual spending for a category, shown under the edited year."""

    year: int
    actuals: tuple[Decimal | None, ...]
    total: Decimal


@dataclass(frozen=True, slots=True)
class PlanCategoryRow:
    category_id: int
    name: str
    parent_id: int | None
    is_child: bool
    uniform_monthly: Decimal | None
    has_any_plan: bool
    has_any_actual: bool
    months: tuple[PlanMonthCell, ...]
    total_planned: Decimal
    total_actual: Decimal
    # December of the year before: January's "previous month", which the
    # twelve columns of a single-year grid cannot hold.
    prev_december_actual: Decimal | None = None
    references: tuple[PlanReferenceRow, ...] = ()

    @property
    def show_actual_row(self) -> bool:
        return (
            self.has_any_actual
            or self.has_any_plan
            or self.uniform_monthly is not None
            or bool(self.prev_december_actual)
        )


@dataclass(frozen=True, slots=True)
class YearPlanSlice:
    year: int
    budget_map: dict[tuple[int, int], Decimal]
    rows: tuple[PlanCategoryRow, ...]
    month_planned_totals: tuple[Decimal, ...]
    month_actual_totals: tuple[Decimal, ...]
    grand_planned: Decimal
    grand_actual: Decimal
    prev_december_actual_total: Decimal = Decimal("0")

    @property
    def month_over_totals(self) -> tuple[bool, ...]:
        """Per month, whether all spending went above all of the plan.

        The rule of a single cell (``is_over_budget``) on the foot of the grid:
        a month with no plan is not over it, however much was spent.
        """
        return tuple(
            bool(planned and actual > planned)
            for planned, actual in zip(
                self.month_planned_totals, self.month_actual_totals, strict=True
            )
        )


@dataclass(frozen=True, slots=True)
class AnnualPlanGrid:
    """The edited year's plan, with actuals of chosen past years as reference rows."""

    edit_year: int
    reference_years: tuple[int, ...]
    year_slice: YearPlanSlice


def build_reference_row(
    *,
    category_id: int,
    year: int,
    actual_map: dict[tuple[int, int], Decimal],
) -> PlanReferenceRow | None:
    """A past year's actuals for one category, or ``None`` when it spent nothing."""
    actuals = tuple(actual_map.get((category_id, month)) for month in range(1, MONTHS_PER_YEAR + 1))
    if not any(actuals):
        return None
    total = sum((amount for amount in actuals if amount), Decimal("0"))
    return PlanReferenceRow(year=year, actuals=actuals, total=total)


def build_category_plan_row(
    *,
    category_id: int,
    name: str,
    parent_id: int | None,
    is_child: bool,
    budget_map: dict[tuple[int, int], Decimal],
    actual_map: dict[tuple[int, int], Decimal],
    prev_actual_map: dict[tuple[int, int], Decimal] | None = None,
    reference_actual_maps: dict[int, dict[tuple[int, int], Decimal]] | None = None,
) -> PlanCategoryRow:
    """Build one category's annual plan row with budget-vs-actual overlay metadata.

    ``prev_actual_map`` is the previous year's actuals (only December is read);
    ``reference_actual_maps`` maps past years to their actuals, newest last.
    """
    uniform_monthly = uniform_monthly_amount(budget_map, category_id)
    has_any_plan = any(
        budget_map.get((category_id, month)) for month in range(1, MONTHS_PER_YEAR + 1)
    )
    has_any_actual = any(
        actual_map.get((category_id, month)) for month in range(1, MONTHS_PER_YEAR + 1)
    )

    months: list[PlanMonthCell] = []
    total_planned = Decimal("0")
    total_actual = Decimal("0")
    for month in range(1, MONTHS_PER_YEAR + 1):
        planned = budget_map.get((category_id, month))
        actual = actual_map.get((category_id, month))
        if planned:
            total_planned += planned
        if actual:
            total_actual += actual
        is_override = (
            planned is not None and uniform_monthly is not None and planned != uniform_monthly
        )
        is_over = bool(actual and planned and actual > planned)
        months.append(
            PlanMonthCell(
                month=month,
                planned=planned,
                actual=actual,
                is_override=is_override,
                is_over_budget=is_over,
            )
        )

    prev_december = (prev_actual_map or {}).get((category_id, MONTHS_PER_YEAR))
    references = tuple(
        reference
        for year, ref_map in sorted((reference_actual_maps or {}).items())
        if (
            reference := build_reference_row(category_id=category_id, year=year, actual_map=ref_map)
        )
        is not None
    )

    return PlanCategoryRow(
        category_id=category_id,
        name=name,
        parent_id=parent_id,
        is_child=is_child,
        uniform_monthly=uniform_monthly,
        has_any_plan=has_any_plan,
        has_any_actual=has_any_actual,
        months=tuple(months),
        total_planned=total_planned,
        total_actual=total_actual,
        prev_december_actual=prev_december or None,
        references=references,
    )


def build_year_plan_slice(
    *,
    year: int,
    sorted_categories: builtins.list[Category],
    budget_map: dict[tuple[int, int], Decimal],
    actual_map: dict[tuple[int, int], Decimal],
    prev_actual_map: dict[tuple[int, int], Decimal] | None = None,
    reference_actual_maps: dict[int, dict[tuple[int, int], Decimal]] | None = None,
) -> YearPlanSlice:
    """Build annual grid data for one year."""
    rows = tuple(
        build_category_plan_row(
            category_id=category.id,
            name=category.name,
            parent_id=category.parent_id,
            is_child=category.parent_id is not None,
            budget_map=budget_map,
            actual_map=actual_map,
            prev_actual_map=prev_actual_map,
            reference_actual_maps=reference_actual_maps,
        )
        for category in sorted_categories
    )
    category_ids = [category.id for category in sorted_categories]
    month_planned = month_planned_totals(budget_map, category_ids)
    month_actual = tuple(
        sum((row.months[idx].actual or Decimal("0") for row in rows), Decimal("0"))
        for idx in range(MONTHS_PER_YEAR)
    )
    return YearPlanSlice(
        year=year,
        budget_map=budget_map,
        rows=rows,
        month_planned_totals=month_planned,
        month_actual_totals=month_actual,
        grand_planned=sum(month_planned, Decimal("0")),
        grand_actual=sum(month_actual, Decimal("0")),
        prev_december_actual_total=sum(
            (row.prev_december_actual or Decimal("0") for row in rows), Decimal("0")
        ),
    )


def split_plan_years(years: Iterable[int]) -> tuple[int, tuple[int, ...]]:
    """The latest selected year is the one being planned; the earlier ones are reference.

    Raises ``ValidationError`` when no year is selected.
    """
    ordered = sorted(set(years))
    if not ordered:
        raise ValidationError(
            "At least one year must be selected",
            message_key="errors.budget.year_required",
        )
    return ordered[-1], tuple(ordered[:-1])


class BudgetService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(
        self, month: int | None = None, year: int | None = None
    ) -> builtins.list[Budget]:
        stmt = (
            select(Budget)
            .options(selectinload(Budget.category))
            .order_by(Budget.year.desc(), Budget.month.desc())
        )
        # A month filter is meaningless without a year, so default to the
        # current one — the documented "month requires year" contract.
        if month is not None and year is None:
            year = datetime.date.today().year
        if year is not None:
            stmt = stmt.where(Budget.year == year)
        if month is not None:
            stmt = stmt.where(Budget.month == month)
        result = await self.session.execute(stmt)
        return builtins.list(result.scalars().all())

    async def list_for_year(self, year: int) -> builtins.list[Budget]:
        """Return all budget entries for every month of the given year."""
        result = await self.session.execute(
            select(Budget)
            .options(selectinload(Budget.category))
            .where(Budget.year == year)
            .order_by(Budget.month)
        )
        return builtins.list(result.scalars().all())

    async def get(self, budget_id: int) -> Budget | None:
        return await self.session.get(Budget, budget_id, options=[selectinload(Budget.category)])

    async def get_by_category_period(
        self, category_id: int, month: int, year: int
    ) -> Budget | None:
        result = await self.session.execute(
            select(Budget).where(
                Budget.category_id == category_id,
                Budget.month == month,
                Budget.year == year,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, data: BudgetCreate) -> Budget:
        budget = Budget(**data.model_dump())
        self.session.add(budget)
        await self.session.commit()
        await self.session.refresh(budget)
        return budget

    async def upsert(self, data: BudgetCreate) -> Budget:
        """Create or update a budget for the given category+period."""
        existing = await self.get_by_category_period(data.category_id, data.month, data.year)
        if existing:
            existing.amount = data.amount
            await self.session.commit()
            await self.session.refresh(existing)
            return existing
        return await self.create(data)

    async def bulk_upsert(self, entries: builtins.list[BudgetCreate]) -> int:
        """Create-or-update many Budget rows in a single transaction.

        Returns the number of rows written. Entries are keyed by
        (category_id, month, year); duplicates in the input sum together.
        """
        if not entries:
            return 0

        wanted = {e.category_id for e in entries}
        found = set(
            (
                await self.session.execute(select(Category.id).where(Category.id.in_(wanted)))
            ).scalars()
        )
        if missing := sorted(wanted - found):
            raise ValidationError(
                f"Categories not found: {', '.join(map(str, missing))}.", code="unknown_category"
            )

        # Sum duplicates coming from multiple lines targeting the same
        # (category, month, year) triplet — callers may produce them.
        merged: dict[tuple[int, int, int], Decimal] = {}
        for e in entries:
            k = (e.category_id, e.month, e.year)
            merged[k] = merged.get(k, Decimal("0")) + e.amount

        # Atomic create-or-update in one statement. The former select-then-
        # insert-or-update shape raced two concurrent applies of a brand-new
        # plan: both read no existing row for a (category, month, year) and both
        # INSERTed it, so the second hit ``uq_budget_category_period``. PostgreSQL
        # ``INSERT … ON CONFLICT DO UPDATE`` (ADR-38 is PostgreSQL-only, so no
        # dialect branch) collapses the two paths into one statement the database
        # serialises itself. On conflict it writes the same columns the old ORM
        # UPDATE path touched — ``amount`` explicitly and ``updated_at`` via its
        # ``onupdate`` — and nothing else. A Core statement carries the family's
        # schema through ``schema_translate_map``; raw ``text()`` SQL would not.
        #
        # Rows are emitted in a stable key order so two overlapping multi-row
        # upserts of the same keys take their row locks in the same order and
        # cannot deadlock. (The asyncpg 32767 bind-parameter cap — four columns a
        # row — allows ~8000 rows, i.e. ~680 categories across twelve months; a
        # plan never approaches that, so no chunking is added.)
        rows = [
            {"category_id": cat_id, "amount": amount, "month": month, "year": yr}
            for (cat_id, month, yr), amount in sorted(merged.items())
        ]
        stmt = pg_insert(Budget).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_budget_category_period",
            set_={"amount": stmt.excluded.amount, "updated_at": func.now()},
        )
        await self.session.execute(stmt)
        await self.session.commit()
        return len(merged)

    async def list_for_month(self, year: int, month: int) -> builtins.list[Budget]:
        """Return all budget entries for a single (year, month)."""
        result = await self.session.execute(
            select(Budget)
            .options(selectinload(Budget.category))
            .where(Budget.year == year, Budget.month == month)
            .order_by(Budget.category_id)
        )
        return builtins.list(result.scalars().all())

    async def copy_forward(
        self,
        from_year: int,
        from_month: int,
        to_year: int,
        to_month: int,
        *,
        overwrite: bool = False,
    ) -> int:
        """Copy every budget row from one month into the next.

        When ``overwrite`` is False (default), categories that already have
        a budget for ``(to_year, to_month)`` keep their existing amount —
        matches the "Allocate *new* month" intent. Returns the number of
        rows actually written (created or updated).
        """
        src = await self.list_for_month(from_year, from_month)
        if not src:
            return 0

        existing = await self.list_for_month(to_year, to_month)
        existing_cats = {b.category_id for b in existing}

        # One ON CONFLICT statement and one commit (``bulk_upsert``): the former
        # per-row ``upsert`` committed each row, so a copy was not atomic and two
        # overlapping copies into an empty month could hit the unique constraint.
        # A month holds one row per category, so bulk_upsert's summing never fires.
        return await self.bulk_upsert(
            [
                BudgetCreate(
                    category_id=src_row.category_id,
                    amount=src_row.amount,
                    month=to_month,
                    year=to_year,
                )
                for src_row in src
                if overwrite or src_row.category_id not in existing_cats
            ]
        )

    async def update(self, budget_id: int, data: BudgetUpdate) -> Budget | None:
        budget = await self.get(budget_id)
        if budget is None:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(budget, field, value)
        await self.session.commit()
        await self.session.refresh(budget)
        return budget

    async def delete(self, budget_id: int) -> bool:
        budget = await self.get(budget_id)
        if budget is None:
            return False
        await self.session.delete(budget)
        await self.session.commit()
        return True

    async def require_expense_category(self, category_id: int) -> Category:
        """The expense category a budget is written for, or a refusal at ``category_id``."""
        category = await self.session.get(Category, category_id)
        if category is None:
            raise NotFoundError(
                f"Category {category_id} not found",
                message_key="errors.budget.category_gone",
                field="category_id",
            )
        if category.type != CategoryType.EXPENSE:
            raise ValidationError(
                "Budgets are kept for expense categories only",
                message_key="errors.budget.expense_only",
                field="category_id",
            )
        return category

    async def set_month(
        self, category_id: int, year: int, month: int, amount: Decimal
    ) -> Decimal | None:
        """One month of a category: an amount above 0 is its budget, 0 removes it.

        Returns what the month holds afterwards.
        """
        await self.require_expense_category(category_id)
        if amount > 0:
            await self._write_months(category_id, year, {month: amount})
            return amount
        await self.session.execute(
            delete(Budget).where(
                Budget.category_id == category_id, Budget.year == year, Budget.month == month
            )
        )
        await self.session.commit()
        return None

    async def fill_year(self, category_id: int, year: int, amount: Decimal) -> tuple[Decimal, ...]:
        """The same amount in every month of a category's year, in one statement."""
        await self.require_expense_category(category_id)
        months = (amount,) * MONTHS_PER_YEAR
        await self._write_months(category_id, year, dict(enumerate(months, start=1)))
        return months

    async def spread_year(
        self, category_id: int, year: int, yearly_total: Decimal
    ) -> tuple[Decimal, ...]:
        """A yearly total over the twelve months (``split_yearly_total``), in one statement."""
        await self.require_expense_category(category_id)
        months = split_yearly_total(yearly_total)
        if min(months) <= 0:
            raise ValidationError(
                "The yearly total is too small to split over twelve months",
                message_key="errors.budget.yearly_total_too_small",
                params={"minimum": "0.12"},
                field="yearly_total",
            )
        await self._write_months(category_id, year, dict(enumerate(months, start=1)))
        return months

    async def clear_year(self, category_id: int, year: int) -> int:
        """Remove every month of a category's year at once. Returns how many there were."""
        await self.require_expense_category(category_id)
        result = await self.session.execute(
            delete(Budget)
            .where(Budget.category_id == category_id, Budget.year == year)
            .returning(Budget.id)
        )
        removed = len(result.all())
        await self.session.commit()
        return removed

    async def copy_previous(self, year: int, month: int, *, overwrite: bool = False) -> int:
        """Copy the month before into ``year``/``month`` (``copy_forward``)."""
        from_year, from_month = previous_month(year, month)
        return await self.copy_forward(from_year, from_month, year, month, overwrite=overwrite)

    async def month_budgets(self, year: int, month: int) -> MonthBudgets:
        """The month's summary rows, and the expense categories that have none."""
        from kaleta.services.category_service import CategoryService

        rows = await self.monthly_summary(month, year)
        categories = await CategoryService(self.session).list(type=CategoryType.EXPENSE)
        taken = {row.category_id for row in rows}
        labels = CategoryService.build_option_labels(categories)
        return MonthBudgets(
            rows=sorted(rows, key=lambda row: text_key(row.category_name)),
            available={cid: label for cid, label in labels.items() if cid not in taken},
        )

    async def _write_months(self, category_id: int, year: int, amounts: dict[int, Decimal]) -> None:
        """Create or update months of one category in one statement and one commit."""
        stmt = pg_insert(Budget).values(
            [
                {"category_id": category_id, "amount": amount, "month": month, "year": year}
                for month, amount in sorted(amounts.items())
            ]
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_budget_category_period",
            set_={"amount": stmt.excluded.amount, "updated_at": func.now()},
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def monthly_summary(self, month: int, year: int) -> builtins.list[CategoryBudgetSummary]:
        """Budget vs actual spending for a single month."""
        last_day = calendar.monthrange(year, month)[1]
        start = datetime.date(year, month, 1)
        end = datetime.date(year, month, last_day)
        return await self.range_summary(start, end)

    async def realization_for_month(
        self,
        year: int,
        month: int,
        *,
        today: datetime.date | None = None,
    ) -> builtins.list[CategoryRealization]:
        """Per-category realization (plan vs actual + pacing) for a single month.

        Rows are returned for every expense category that has either a budget
        entry in the month or actual spending in it. Sorted worst-pace first
        (over-budget → warning → on-track; within each bucket, higher
        pace_delta first).
        """
        if today is None:
            today = datetime.date.today()

        last_day = calendar.monthrange(year, month)[1]
        month_start = datetime.date(year, month, 1)
        month_end = datetime.date(year, month, last_day)

        if today < month_start:
            elapsed_pct = 0.0
        elif today > month_end:
            elapsed_pct = 100.0
        else:
            elapsed_pct = (today.day / last_day) * 100.0

        budget_rows = await self.session.execute(
            select(Budget)
            .options(selectinload(Budget.category).selectinload(Category.parent))
            .where(Budget.month == month, Budget.year == year)
        )
        budgets = builtins.list(budget_rows.scalars().all())
        planned: dict[int, Decimal] = {b.category_id: b.amount for b in budgets}

        parent_lookup: dict[int, tuple[int | None, str | None, str]] = {
            b.category_id: (
                b.category.parent_id,
                b.category.parent.name if b.category.parent else None,
                b.category.name,
            )
            for b in budgets
        }

        flow = categorised_flows_selectable()
        actuals_rows = await self.session.execute(
            select(flow.c.category_id, func.sum(flow.c.amount).label("total"))
            .where(
                flow.c.type == TransactionType.EXPENSE,
                flow.c.date >= month_start,
                flow.c.date <= month_end,
                flow.c.is_internal_transfer == False,  # noqa: E712
                flow.c.category_id.isnot(None),
                flow.c.transaction_id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(flow.c.category_id)
        )
        actuals: dict[int, Decimal] = {row.category_id: row.total for row in actuals_rows}

        missing_ids = [cid for cid in actuals if cid not in parent_lookup]
        if missing_ids:
            cats_result = await self.session.execute(
                select(Category)
                .options(selectinload(Category.parent))
                .where(Category.id.in_(missing_ids), Category.type == CategoryType.EXPENSE)
            )
            for cat in cats_result.scalars().all():
                parent_lookup[cat.id] = (
                    cat.parent_id,
                    cat.parent.name if cat.parent else None,
                    cat.name,
                )

        # A note explains *pace*, and pace only means something while the month
        # is still running: a finished month has nothing left to expect, and a
        # future one has not started to fall behind. Deciding that first keeps
        # every other month from expanding a schedule it will not read.
        explain = month_start <= today <= month_end
        # One pass over the month's schedule for every row, not one per row.
        schedule = await self._expense_schedule(month_start, month_end) if explain else {}

        rows: builtins.list[CategoryRealization] = []
        for cat_id, (parent_id, parent_name, name) in parent_lookup.items():
            planned_amt = planned.get(cat_id, Decimal("0"))
            actual_amt = actuals.get(cat_id, Decimal("0"))
            used_pct = (
                float(actual_amt / planned_amt * 100)
                if planned_amt > 0
                else (float("inf") if actual_amt > 0 else 0.0)
            )
            rows.append(
                CategoryRealization(
                    category_id=cat_id,
                    category_name=name,
                    parent_id=parent_id,
                    parent_name=parent_name,
                    planned=planned_amt,
                    actual=actual_amt,
                    elapsed_pct=elapsed_pct,
                    used_pct=used_pct,
                    note=(
                        realization_note(
                            planned=planned_amt,
                            actual=actual_amt,
                            used_pct=used_pct,
                            occurrences=schedule.get(cat_id, []),
                            today=today,
                        )
                        if explain
                        else None
                    ),
                )
            )

        status_order = {
            RealizationStatus.OVER: 0,
            RealizationStatus.WARNING: 1,
            RealizationStatus.ON_TRACK: 2,
        }
        rows.sort(key=lambda r: (status_order[r.status], -r.pace_delta, r.category_name))
        return rows

    async def _expense_schedule(
        self, start: datetime.date, end: datetime.date
    ) -> dict[int, builtins.list[ScheduledExpense]]:
        """Planned expenses in the window, by category, each marked posted or not.

        Both halves matter. The whole schedule says *what the month is for* —
        a rent row is explained by the rent being due on the 1st, whether or
        not that occurrence has since been booked. Only the unbooked ones can
        be announced as still to come: a posted occurrence is already in the
        actuals, and naming it would count the same money twice. The planned
        service keeps that bookkeeping itself, so neither half needs the
        amount-and-date guesswork open question 1 rules out.
        """
        planned_svc = PlannedTransactionService(self.session)
        occurrences = await planned_svc.get_occurrences(start, end)
        outstanding = {
            (occ.planned_id, occ.date)
            for occ in await planned_svc.get_occurrences(start, end, exclude_posted=True)
        }
        schedule: dict[int, builtins.list[ScheduledExpense]] = {}
        for occ in occurrences:
            if occ.type != TransactionType.EXPENSE or occ.category_id is None:
                continue
            schedule.setdefault(occ.category_id, []).append(
                ScheduledExpense(
                    date=occ.date,
                    amount=occ.amount,
                    posted=(occ.planned_id, occ.date) not in outstanding,
                )
            )
        return schedule

    async def range_summary(
        self, start: datetime.date, end: datetime.date
    ) -> builtins.list[CategoryBudgetSummary]:
        """Aggregate budget vs actual spending over an arbitrary date range.

        Includes:
        - All expense categories with a budget entry in the period.
        - All expense categories with actual spending in the period (even if unbudgeted).
        Budget amount is 0 for unbudgeted categories.
        """
        if end < start:
            raise ValidationError(
                f"The range ends ({end}) before it starts ({start}).", code="invalid_date_range"
            )
        start_key = start.year * 12 + start.month
        end_key = end.year * 12 + end.month
        budget_key = Budget.year * 12 + Budget.month

        # Load budget rows
        budget_result = await self.session.execute(
            select(Budget)
            .options(selectinload(Budget.category))
            .where(budget_key >= start_key, budget_key <= end_key)
        )
        budgets = list(budget_result.scalars().all())

        budget_totals: dict[int, Decimal] = {}
        category_names: dict[int, str] = {}
        for b in budgets:
            budget_totals[b.category_id] = budget_totals.get(b.category_id, Decimal("0")) + b.amount
            category_names[b.category_id] = b.category.name

        # Load ALL expense category names (for unbudgeted categories with spending)
        cats_result = await self.session.execute(
            select(Category.id, Category.name).where(Category.type == CategoryType.EXPENSE)
        )
        all_expense_cats: dict[int, str] = {row.id: row.name for row in cats_result}

        # Load actual expenses in period (all expense categories)
        flow = categorised_flows_selectable()
        actuals_result = await self.session.execute(
            select(flow.c.category_id, func.sum(flow.c.amount).label("total"))
            .where(
                flow.c.type == TransactionType.EXPENSE,
                flow.c.date >= start,
                flow.c.date <= end,
                flow.c.is_internal_transfer == False,  # noqa: E712
                flow.c.category_id.isnot(None),
                flow.c.transaction_id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(flow.c.category_id)
        )
        actuals: dict[int, Decimal] = {row.category_id: row.total for row in actuals_result}

        # Union: categories with a budget OR with actual spending
        all_cat_ids = set(budget_totals.keys()) | {
            cid for cid in actuals if cid in all_expense_cats
        }

        return sorted(
            [
                CategoryBudgetSummary(
                    category_id=cat_id,
                    category_name=category_names.get(cat_id)
                    or all_expense_cats.get(cat_id, "Unknown"),
                    budget_amount=budget_totals.get(cat_id, Decimal("0")),
                    actual_amount=actuals.get(cat_id, Decimal("0")),
                )
                for cat_id in all_cat_ids
            ],
            key=lambda s: s.category_name,
        )

    async def actuals_by_category_month(self, year: int) -> dict[tuple[int, int], Decimal]:
        """Return {(category_id, month): actual_amount} for expense transactions."""
        flow = categorised_flows_selectable()
        result = await self.session.execute(
            select(
                flow.c.category_id,
                extract("month", flow.c.date).label("month"),
                func.sum(flow.c.amount).label("total"),
            )
            .where(
                flow.c.type == TransactionType.EXPENSE,
                flow.c.date >= datetime.date(year, 1, 1),
                flow.c.date <= datetime.date(year, 12, 31),
                flow.c.is_internal_transfer == False,  # noqa: E712
                flow.c.category_id.isnot(None),
                flow.c.transaction_id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(flow.c.category_id, extract("month", flow.c.date))
        )
        return {(int(row.category_id), int(row.month)): row.total for row in result}

    async def load_annual_plan_grid(self, years: Iterable[int]) -> AnnualPlanGrid:
        """Load the plan grid: the latest of ``years`` is edited, earlier ones are reference.

        Actuals of the year before the edited one are loaded too, so January can
        show December's spending beside it.
        """
        from kaleta.services.category_service import CategoryService

        edit_year, reference_years = split_plan_years(years)
        categories = await CategoryService(self.session).list(type=CategoryType.EXPENSE)
        sorted_categories = CategoryService.sort_with_children(categories)

        actual_maps: dict[int, dict[tuple[int, int], Decimal]] = {}
        for year in {edit_year, edit_year - 1, *reference_years}:
            actual_maps[year] = await self.actuals_by_category_month(year)
        budget_map = budgets_to_map(await self.list_for_year(edit_year))

        slice_ = build_year_plan_slice(
            year=edit_year,
            sorted_categories=sorted_categories,
            budget_map=budget_map,
            actual_map=actual_maps[edit_year],
            prev_actual_map=actual_maps[edit_year - 1],
            reference_actual_maps={year: actual_maps[year] for year in reference_years},
        )
        return AnnualPlanGrid(
            edit_year=edit_year, reference_years=reference_years, year_slice=slice_
        )
