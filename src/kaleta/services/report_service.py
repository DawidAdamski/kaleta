# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canned financial reports.

This service is the single source of truth for the "golden standard" reports
surfaced by the Reports library and by the Dashboard widgets. Each method
returns a typed dataclass so views and CSV export can share a shape.

Reports layer architecture:
- Low-level helpers (_month_bounds, _tx_in_range, etc.) sit at the top.
- Each public report method composes those helpers into a single query
  and returns a dataclass. No chart building here — that's view layer.
- Kept existing methods (`total_balance`, `current_month_summary`,
  `cashflow_last_n_months`, `recent_transactions`) because Dashboard + tests
  already consume them.
"""

from __future__ import annotations

import calendar
import datetime
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import Row, Select, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.exceptions import ValidationError
from kaleta.models.budget import Budget
from kaleta.models.category import Category
from kaleta.models.payee import Payee
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.services.account_service import AccountService
from kaleta.services.categorised_flows import categorised_flows_selectable
from kaleta.services.loan_links import loan_linked_transaction_ids
from kaleta.services.text_order import text_key

#: Money is rounded to the grosz here, not in whatever formats it.
_CENT = Decimal("0.01")

#: The longest date range one report may cover.
MAX_REPORT_SPAN_DAYS = 366
#: The share of income a month should keep. There is no setting for it yet
#: (open question 2 of the restyle-dashboard plan), so every page uses this one.
SAVINGS_RATE_TARGET_PCT = Decimal("20")
#: The years a report may be asked for (the bounds of the API's ``year``).
_FIRST_YEAR, _LAST_YEAR = 1970, 2100

# ── Shared dataclasses ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _CategoryTotal:
    """One (category name, flow type) total; ``name`` is None for uncategorised."""

    name: str | None
    type: TransactionType
    total: Decimal


@dataclass
class MonthCashflow:
    year: int
    month: int
    income: Decimal
    expenses: Decimal

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"

    @property
    def net(self) -> Decimal:
        return self.income - self.expenses


@dataclass
class CategoryAmount:
    """Pair of (category name, amount) used across several reports."""

    category: str
    amount: Decimal


#: Which way loan money went: lent out or repaid (``out``), borrowed or paid back (``in``).
LoanDirection = Literal["out", "in"]


@dataclass
class IncomeStatement:
    """Personal P&L for a single month: income - expenses by category."""

    year: int
    month: int
    income_by_category: list[CategoryAmount]
    expense_by_category: list[CategoryAmount]
    #: Personal-loan money, kept out of income and expenses: principal lent
    #: out or repaid (``loans_out``) and borrowed or paid back (``loans_in``).
    loans_out: Decimal = Decimal("0")
    loans_in: Decimal = Decimal("0")

    @property
    def total_income(self) -> Decimal:
        return sum((c.amount for c in self.income_by_category), Decimal("0"))

    @property
    def total_expenses(self) -> Decimal:
        return sum((c.amount for c in self.expense_by_category), Decimal("0"))

    @property
    def net_income(self) -> Decimal:
        return self.total_income - self.total_expenses

    @property
    def loan_lines(self) -> list[tuple[LoanDirection, Decimal]]:
        """The loan money that moved, lent first; a direction with none is left out."""
        lines: list[tuple[LoanDirection, Decimal]] = [
            ("out", self.loans_out),
            ("in", self.loans_in),
        ]
        return [(direction, amount) for direction, amount in lines if amount]


@dataclass(frozen=True)
class ReportPeriods:
    """What a report's period controls offer, and where they start."""

    today: datetime.date
    #: Every year with a transaction, and this year, oldest first.
    years: tuple[int, ...]

    @property
    def month_start(self) -> datetime.date:
        return self.today.replace(day=1)


@dataclass
class BudgetVarianceRow:
    category: str
    planned: Decimal
    actual: Decimal
    #: The category the row is about; ``None`` for spending without one.
    category_id: int | None = None

    @property
    def variance(self) -> Decimal:
        """Positive = under budget (good). Negative = over budget."""
        return self.planned - self.actual

    @property
    def variance_pct(self) -> Decimal | None:
        if self.planned == 0:
            return None
        return (self.variance / self.planned) * Decimal("100")

    @property
    def overspend(self) -> Decimal:
        """How far past plan this row went; 0 or less when it did not.

        The mirror of :attr:`variance`, which is signed the other way round
        (positive = under budget). Having both named saves every caller from
        flipping the sign by hand — and from getting it wrong.
        """
        return self.actual - self.planned

    @property
    def spent_pct(self) -> Decimal | None:
        """Actual as a percentage of plan: 115 means 15% over."""
        if self.planned == 0:
            return None
        return (self.actual / self.planned) * Decimal("100")

    @property
    def over_budget(self) -> bool:
        return self.actual > self.planned and self.planned > 0

    def is_severely_over(self, threshold_pct: Decimal) -> bool:
        """Past *threshold_pct* of plan.

        Where a caller draws the line between "watch this" and "this is a
        problem". A row with no plan is neither, the same answer
        :attr:`over_budget` gives it — unbudgeted spending is a different
        story, told by a different widget.
        """
        spent = self.spent_pct
        return spent is not None and spent >= threshold_pct


@dataclass
class BudgetVarianceReport:
    year: int
    month: int
    rows: list[BudgetVarianceRow]

    @property
    def total_planned(self) -> Decimal:
        return sum((r.planned for r in self.rows), Decimal("0"))

    @property
    def total_actual(self) -> Decimal:
        return sum((r.actual for r in self.rows), Decimal("0"))

    @property
    def over_budget_rows(self) -> list[BudgetVarianceRow]:
        return [r for r in self.rows if r.over_budget]


@dataclass
class SavingsRatePoint:
    year: int
    month: int
    income: Decimal
    expenses: Decimal

    @property
    def savings(self) -> Decimal:
        return self.income - self.expenses

    @property
    def rate_pct(self) -> Decimal | None:
        """(income - expenses) / income, in %. None when no income."""
        if self.income <= 0:
            return None
        return (self.savings / self.income) * Decimal("100")

    @property
    def empty(self) -> bool:
        """No income and no expense in the month."""
        return self.income == 0 and self.expenses == 0

    def meets_target(self, target_pct: Decimal) -> bool:
        """Kept at least *target_pct* of income. A month with no income has not."""
        rate = self.rate_pct
        return rate is not None and rate >= target_pct

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"


@dataclass
class KpiPeriodDelta:
    """Change from a reference period to the current KPI value."""

    absolute: Decimal | None
    percent: Decimal | None = None
    rate_points: Decimal | None = None
    reference_date: datetime.date | None = None
    reference_year: int | None = None
    reference_month: int | None = None

    @property
    def available(self) -> bool:
        return self.absolute is not None or self.rate_points is not None


@dataclass(frozen=True)
class SafeToSpendBar:
    """The safe-to-spend bar: three shares, in percent, that add up to 100."""

    committed_pct: Decimal
    spent_pct: Decimal
    free_pct: Decimal
    #: What the free segment stands for. Clamped at zero, as the segment is: a
    #: month already overspent shows no free money, not less than none. How far
    #: over is the figure above the bar.
    free_shown: Decimal


@dataclass(frozen=True)
class SafeToSpend:
    """What is left of this month once what is already promised is set aside.

    The dashboard hero (artboard 1f) answers one question — *am I on track
    this month?* — and a balance cannot answer it, because a balance does not
    know that the rent leaves on the 28th. Everything here is stated as a
    positive magnitude; the sign lives in the arithmetic, not in the fields.
    """

    #: The day these figures were computed for; the month is the one it falls
    #: in. A field for the month as well would allow a pair that disagree, and
    #: the only sensible answer to "what is left of March, on a day in June?"
    #: is that the question is wrong.
    today: datetime.date
    #: Posted, non-transfer income this month.
    income: Decimal
    #: Still due before the month ends: unposted planned expenses and
    #: projected subscription charges.
    committed: Decimal
    #: Posted, non-transfer expenses this month.
    spent: Decimal
    #: Mean daily spend over the 30 days ending today.
    trailing_avg_per_day: Decimal

    @property
    def free(self) -> Decimal:
        """Income minus what is promised minus what is gone. May be negative."""
        return self.income - self.committed - self.spent

    @property
    def days_left(self) -> int:
        """Days still to live through, today included.

        Today counts: the month is not over while you can still spend in it,
        and a zero here would make ``per_day`` undefined on the 31st.
        """
        last_day = calendar.monthrange(self.today.year, self.today.month)[1]
        return last_day - self.today.day + 1

    @property
    def per_day(self) -> Decimal:
        """What ``free`` comes to per remaining day, to the grosz."""
        return (self.free / self.days_left).quantize(_CENT, rounding=ROUND_HALF_UP)

    @property
    def spendable(self) -> bool:
        """Is there anything left, or is the month already past its end?

        Zero counts as spendable. It is the state of an empty ledger and of
        the first of the month before anything has posted, and telling
        somebody with nothing in the app that they are ``0.00 over`` is a
        worse answer than telling them they have ``0.00 a day``.
        """
        return self.free >= 0

    @property
    def bar(self) -> SafeToSpendBar | None:
        """The bar's shares, or ``None`` when there is nothing to draw.

        Each part is clamped at zero, so an overspent month's negative free money
        does not push the other two segments past the end of the track.
        """
        zero = Decimal("0")
        committed, spent, free = (
            max(part, zero) for part in (self.committed, self.spent, self.free)
        )
        whole = committed + spent + free
        if whole <= 0:
            return None
        place = Decimal("0.0001")
        return SafeToSpendBar(
            committed_pct=(committed / whole * 100).quantize(place, rounding=ROUND_HALF_UP),
            spent_pct=(spent / whole * 100).quantize(place, rounding=ROUND_HALF_UP),
            free_pct=(free / whole * 100).quantize(place, rounding=ROUND_HALF_UP),
            free_shown=free.quantize(_CENT),
        )


@dataclass
class MerchantSpend:
    name: str
    amount: Decimal
    count: int


@dataclass
class YoYRow:
    month: int
    this_year: Decimal
    last_year: Decimal

    @property
    def delta(self) -> Decimal:
        return self.this_year - self.last_year

    @property
    def delta_pct(self) -> Decimal | None:
        if self.last_year == 0:
            return None
        return (self.delta / self.last_year) * Decimal("100")


@dataclass
class YoYComparison:
    year: int
    rows: list[YoYRow]  # one per month, 1..12
    basis: str  # "expense" or "income"
    #: The months the year has had so far: 12 for a past year, up to this one
    #: (unfinished) for the current year. The "to date" totals cover these.
    months_compared: int = 12

    @property
    def total_this_year(self) -> Decimal:
        return sum((r.this_year for r in self.rows), Decimal("0"))

    @property
    def total_last_year(self) -> Decimal:
        return sum((r.last_year for r in self.rows), Decimal("0"))

    @property
    def total_delta(self) -> Decimal:
        return self.total_this_year - self.total_last_year

    @property
    def empty(self) -> bool:
        """Nothing on this basis in either year."""
        return all(r.this_year == 0 and r.last_year == 0 for r in self.rows)

    @property
    def this_year_to_date(self) -> Decimal:
        rows = self.rows[: self.months_compared]
        return sum((r.this_year for r in rows), Decimal("0"))

    @property
    def last_year_same_months(self) -> Decimal:
        rows = self.rows[: self.months_compared]
        return sum((r.last_year for r in rows), Decimal("0"))

    @property
    def delta_to_date(self) -> Decimal:
        return self.this_year_to_date - self.last_year_same_months

    @property
    def favourable(self) -> bool | None:
        """Whether the change to date is good news: less spent, or more earned.

        ``None`` when nothing changed.
        """
        delta = self.delta_to_date
        if delta == 0:
            return None
        return (delta < 0) if self.basis == TransactionType.EXPENSE.value else (delta > 0)


@dataclass
class YTDSummary:
    year: int
    income: Decimal
    expenses: Decimal
    top_expense_categories: list[CategoryAmount]
    #: The days summed, both included: 1 January to today for the current year,
    #: the whole year for another.
    start: datetime.date
    end: datetime.date

    @property
    def net(self) -> Decimal:
        return self.income - self.expenses

    @property
    def empty(self) -> bool:
        """No income and no expense in the period."""
        return self.income == 0 and self.expenses == 0

    def share_pct(self, amount: Decimal) -> Decimal:
        """``amount`` as a share of all the period's expenses, 0–100, not of the listed ten."""
        if self.expenses <= 0:
            return Decimal("0")
        return (amount / self.expenses) * Decimal("100")

    @property
    def savings_rate_pct(self) -> Decimal | None:
        if self.income <= 0:
            return None
        return (self.net / self.income) * Decimal("100")


@dataclass
class LargeTransaction:
    date: datetime.date
    account: str
    category: str
    description: str
    amount: Decimal
    type: TransactionType
    id: int = 0
    account_id: int = 0


@dataclass
class LargestExpenses:
    """The largest expenses dated from ``start`` to ``end``, both days included."""

    start: datetime.date
    end: datetime.date
    rows: list[LargeTransaction]


@dataclass
class SpendingByCategory:
    """Flat list of expense categories ranked by amount for a date range."""

    start: datetime.date
    end: datetime.date
    rows: list[CategoryAmount] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((r.amount for r in self.rows), Decimal("0"))

    def share_pct(self, amount: Decimal) -> Decimal:
        """Return category amount as a percentage of total spend (0–100)."""
        divisor = self.total if self.total > 0 else Decimal("1")
        return (amount / divisor) * Decimal("100")


# ── Helpers ───────────────────────────────────────────────────────────────────


def _month_bounds(year: int, month: int) -> tuple[datetime.date, datetime.date]:
    """Return [start, end) for the given calendar month."""
    start = datetime.date(year, month, 1)
    end = datetime.date(year + 1, 1, 1) if month == 12 else datetime.date(year, month + 1, 1)
    return start, end


def check_report_range(start: datetime.date, end: datetime.date) -> None:
    """Refuse a range that ends before it starts, or spans over a report's limit.

    ``end`` is exclusive: a page that lets the member pick the last day asks for
    it as ``last``, and ``report_window.ReportWindow`` passes the day after. The
    refusal is about the field ``end``, where the period controls show it.
    """
    if end <= start:
        raise ValidationError(
            "end must be after start",
            message_key="errors.report.range_reversed",
            field="end",
        )
    if (end - start).days > MAX_REPORT_SPAN_DAYS:
        raise ValidationError(
            f"The range may span at most {MAX_REPORT_SPAN_DAYS} days.",
            message_key="errors.report.range_too_long",
            params={"days": MAX_REPORT_SPAN_DAYS},
            field="end",
        )


# ── Service ───────────────────────────────────────────────────────────────────


class ReportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def average_savings_rate_pct(points: list[SavingsRatePoint]) -> Decimal:
        """Mean savings rate across months; months without income count as 0%."""
        if not points:
            return Decimal("0")
        total = sum((p.rate_pct or Decimal("0") for p in points), start=Decimal("0"))
        return total / len(points)

    @staticmethod
    def mean_savings_rate_pct(points: list[SavingsRatePoint]) -> Decimal | None:
        """Mean over the months that *have* a rate, or ``None`` when none do.

        The difference from :meth:`average_savings_rate_pct` is what a month
        with no income means. That method reads it as a real 0% — right for a
        chart of a ledger you have been keeping. This one reads it as no
        answer, which is what a headline figure needs: ``savings_rate``
        zero-fills, so a ledger one month old arrives as five months that
        predate it plus one real one, and counting the five as zeroes turns a
        20% month into "3.3%" — a figure for a period the user did not have.
        """
        rated = [point.rate_pct for point in points if point.rate_pct is not None]
        if not rated:
            return None
        return sum(rated, start=Decimal("0")) / len(rated)

    # ── Legacy helpers (used by Dashboard) ───────────────────────────────────

    async def total_balance(self) -> Decimal:
        balances = await AccountService(self.session).balances()
        return sum(balances.values(), start=Decimal("0.00"))

    async def _net_flow_since(self, since: datetime.date) -> Decimal:
        """Net balance change from non-transfer txs strictly after *since*."""
        result = await self.session.execute(
            select(Transaction.type, func.sum(Transaction.amount).label("total"))
            .where(
                Transaction.date > since,
                Transaction.is_internal_transfer == False,  # noqa: E712
            )
            .group_by(Transaction.type)
        )
        net = Decimal("0")
        for row in result:
            if row.type == TransactionType.INCOME:
                net += Decimal(str(row.total))
            elif row.type == TransactionType.EXPENSE:
                net -= Decimal(str(row.total))
        return net

    async def balance_delta_vs_days_ago(self, days: int = 30) -> KpiPeriodDelta:
        """Compare current aggregate balance to the balance *days* ago."""
        today = datetime.date.today()
        ref = today - datetime.timedelta(days=days)
        current = await self.total_balance()
        prior = current - await self._net_flow_since(ref)
        if prior == Decimal("0") and current == Decimal("0"):
            return KpiPeriodDelta(
                absolute=None,
                percent=None,
                reference_date=ref,
            )
        absolute = current - prior
        pct: Decimal | None = None
        if prior != Decimal("0"):
            pct = (absolute / abs(prior)) * Decimal("100")
        return KpiPeriodDelta(absolute=absolute, percent=pct, reference_date=ref)

    async def _month_summary(self, year: int, month: int) -> tuple[Decimal, Decimal]:
        start, end = _month_bounds(year, month)
        result = await self.session.execute(
            select(Transaction.type, func.sum(Transaction.amount).label("total"))
            .where(
                Transaction.date >= start,
                Transaction.date < end,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(Transaction.type)
        )
        income = Decimal("0.00")
        expenses = Decimal("0.00")
        for row in result:
            if row.type == TransactionType.INCOME:
                income = Decimal(str(row.total))
            elif row.type == TransactionType.EXPENSE:
                expenses = Decimal(str(row.total))
        return income, expenses

    async def current_month_summary(self) -> tuple[Decimal, Decimal]:
        today = datetime.date.today()
        return await self._month_summary(today.year, today.month)

    async def current_month_point(self) -> SavingsRatePoint:
        """This month as one point: income, expenses, savings and the kept rate.

        The same figures ``current_month_summary`` returns, but carrying the
        savings-rate rules with them, so a caller that needs the rate does not
        re-derive it.
        """
        today = datetime.date.today()
        income, expenses = await self._month_summary(today.year, today.month)
        return SavingsRatePoint(today.year, today.month, income, expenses)

    async def safe_to_spend(self, *, today: datetime.date | None = None) -> SafeToSpend:
        """Income minus what is already promised minus what is already gone.

        The reference day, not a month, is the argument: ``days_left`` and
        "still due" are both questions about a *day*, and a month on its own
        cannot answer either. The month is the one *today* falls in.
        """
        ref = today or datetime.date.today()
        income, spent = await self._month_summary(ref.year, ref.month)
        committed = await self._committed_rest_of_month(ref)
        return SafeToSpend(
            today=ref,
            income=income,
            committed=committed,
            spent=spent,
            trailing_avg_per_day=await self._trailing_avg_spend_per_day(ref),
        )

    async def _committed_rest_of_month(self, ref: datetime.date) -> Decimal:
        """Money this month is already spoken for, from *ref* to month end.

        Two sources, both windowed from *ref* forward so nothing already
        posted is counted twice: planned occurrences (asked for with
        ``exclude_posted``, which is the real de-duplication — a planned
        transaction knows which transaction posted it) and projected
        subscription charges (which know nothing of the kind: no transaction
        carries a subscription id, so a charge dated before today is the only
        one that can be assumed paid).

        The window starts at *ref* inclusive, so a subscription that bills
        today and has already been paid today is counted in both ``spent`` and
        ``committed``. The alternative — starting tomorrow — drops a charge
        due today that has *not* been paid, and for a figure whose job is to
        stop you overspending, being told you have less than you do for part
        of one day is the better of the two errors.
        """
        from kaleta.services.planned_transaction_service import PlannedTransactionService
        from kaleta.services.wizard_projection_service import WizardProjectionService

        last_day = calendar.monthrange(ref.year, ref.month)[1]
        end = datetime.date(ref.year, ref.month, last_day)

        occurrences = await PlannedTransactionService(self.session).get_occurrences(
            ref, end, account_id=None, active_only=True, exclude_posted=True
        )
        planned = [occ for occ in occurrences if occ.type == TransactionType.EXPENSE]
        committed = sum((occ.amount for occ in planned), Decimal("0.00"))
        # A tally, not a set, and consumed one charge at a time below: one plan
        # can stand in for one subscription charge, not for every charge that
        # happens to share its day and amount. Two 50 zł plans on one day are
        # two payments, and so are two 50 zł subscriptions.
        unmatched = Counter((occ.date, occ.amount) for occ in planned)

        projection = await WizardProjectionService(self.session).get_payment_calendar_sources(
            ref, end
        )
        for charge in projection.subscription_charges:
            # A subscription that is *also* a planned transaction would
            # otherwise be promised twice on the same day for the same money.
            key = (charge.date, charge.amount)
            if unmatched[key]:
                unmatched[key] -= 1
                continue
            committed += charge.amount
        return committed

    async def _trailing_avg_spend_per_day(self, ref: datetime.date, days: int = 30) -> Decimal:
        """Mean posted expense per day over the *days* ending on *ref*.

        The divisor is the window, not the number of days that had spending:
        a day you spent nothing on is a day you spent nothing on, and it is
        what makes this comparable to the hero's per-day figure.
        """
        since = ref - datetime.timedelta(days=days - 1)
        result = await self.session.execute(
            select(func.sum(Transaction.amount)).where(
                Transaction.date >= since,
                Transaction.date <= ref,
                Transaction.type == TransactionType.EXPENSE,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
        )
        total = result.scalar()
        spent = Decimal(str(total)) if total else Decimal("0.00")
        return (spent / days).quantize(_CENT, rounding=ROUND_HALF_UP)

    async def month_net_delta(self) -> KpiPeriodDelta:
        """Current calendar month net vs the previous month."""
        today = datetime.date.today()
        cur_income, cur_expenses = await self._month_summary(today.year, today.month)
        current_net = cur_income - cur_expenses

        if today.month == 1:
            ref_year, ref_month = today.year - 1, 12
        else:
            ref_year, ref_month = today.year, today.month - 1

        prev_income, prev_expenses = await self._month_summary(ref_year, ref_month)
        prior_net = prev_income - prev_expenses

        absolute = current_net - prior_net
        pct: Decimal | None = None
        if prior_net != Decimal("0"):
            pct = (absolute / abs(prior_net)) * Decimal("100")

        return KpiPeriodDelta(
            absolute=absolute,
            percent=pct,
            reference_year=ref_year,
            reference_month=ref_month,
        )

    async def savings_rate_delta(self) -> KpiPeriodDelta:
        """Current month savings rate vs previous month (percentage points)."""
        today = datetime.date.today()
        cur_income, cur_expenses = await self._month_summary(today.year, today.month)
        current_rate: Decimal | None
        if cur_income <= 0:
            current_rate = None
        else:
            current_rate = ((cur_income - cur_expenses) / cur_income) * Decimal("100")

        if today.month == 1:
            ref_year, ref_month = today.year - 1, 12
        else:
            ref_year, ref_month = today.year, today.month - 1

        prev_income, prev_expenses = await self._month_summary(ref_year, ref_month)
        prior_rate: Decimal | None
        if prev_income <= 0:
            prior_rate = None
        else:
            prior_rate = ((prev_income - prev_expenses) / prev_income) * Decimal("100")

        rate_points: Decimal | None = None
        if current_rate is not None and prior_rate is not None:
            rate_points = current_rate - prior_rate

        return KpiPeriodDelta(
            absolute=None,
            rate_points=rate_points,
            reference_year=ref_year,
            reference_month=ref_month,
        )

    async def cashflow_last_n_months(
        self, n: int = 6, today: datetime.date | None = None
    ) -> list[MonthCashflow]:
        today = today or datetime.date.today()
        months: list[tuple[int, int]] = []
        for i in range(n - 1, -1, -1):
            m = today.month - i
            y = today.year
            while m <= 0:
                m += 12
                y -= 1
            months.append((y, m))

        start_date = datetime.date(months[0][0], months[0][1], 1)

        result = await self.session.execute(
            select(
                extract("year", Transaction.date).label("year"),
                extract("month", Transaction.date).label("month"),
                Transaction.type,
                func.sum(Transaction.amount).label("total"),
            )
            .where(
                Transaction.date >= start_date,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by("year", "month", Transaction.type)
            .order_by("year", "month")
        )

        data: dict[tuple[int, int], dict[str, Decimal]] = {
            (y, m): {"income": Decimal("0.00"), "expenses": Decimal("0.00")} for y, m in months
        }
        for row in result:
            key = (int(row.year), int(row.month))
            if key not in data:
                continue
            if row.type == TransactionType.INCOME:
                data[key]["income"] = Decimal(str(row.total))
            elif row.type == TransactionType.EXPENSE:
                data[key]["expenses"] = Decimal(str(row.total))

        return [
            MonthCashflow(
                year=y, month=m, income=data[(y, m)]["income"], expenses=data[(y, m)]["expenses"]
            )
            for y, m in months
        ]

    async def recent_transactions(self, limit: int = 10) -> list[Transaction]:
        result = await self.session.execute(
            select(Transaction)
            .options(selectinload(Transaction.account), selectinload(Transaction.category))
            .where(Transaction.is_internal_transfer == False)  # noqa: E712
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # ── Canonical finance reports ────────────────────────────────────────────

    async def periods(self, today: datetime.date) -> ReportPeriods:
        """The years a report offers: from the first transaction's to the last's.

        This year is always one of them, so an empty ledger still has a year.
        """
        result = await self.session.execute(
            select(func.min(Transaction.date), func.max(Transaction.date))
        )
        first, last = result.one()
        oldest = min(today.year, first.year if first else today.year)
        newest = max(today.year, last.year if last else today.year)
        years = range(max(oldest, _FIRST_YEAR), min(newest, _LAST_YEAR) + 1)
        return ReportPeriods(today=today, years=tuple(years))

    async def income_statement(self, year: int, month: int) -> IncomeStatement:
        """Personal P&L for one month, broken out by category."""
        start, end = _month_bounds(year, month)
        rows = await self._sum_by_category(start, end)

        income_rows = [r for r in rows if r.type == TransactionType.INCOME]
        expense_rows = [r for r in rows if r.type == TransactionType.EXPENSE]
        loans_in, loans_out = await self._loan_flows(start, end)

        return IncomeStatement(
            year=year,
            month=month,
            income_by_category=[
                CategoryAmount(category=r.name or "—", amount=Decimal(str(r.total)))
                for r in income_rows
            ],
            expense_by_category=[
                CategoryAmount(category=r.name or "—", amount=Decimal(str(r.total)))
                for r in expense_rows
            ],
            loans_out=loans_out,
            loans_in=loans_in,
        )

    async def budget_variance(self, year: int, month: int) -> BudgetVarianceReport:
        """Plan vs actual per expense category for one calendar month.

        Rows include every category that either had a budget OR had actual
        spending — so the view can surface under-budget AND unbudgeted blow-ups.
        Spending without a category is a row of its own (``category_id`` None).
        Categories are told apart by id: two that share a name keep a row and a
        plan each.
        """
        start, end = _month_bounds(year, month)

        budget_res = await self.session.execute(
            select(Budget)
            .options(selectinload(Budget.category))
            .where(Budget.year == year, Budget.month == month)
        )
        budgets = [b for b in budget_res.scalars().all() if b.category is not None]
        planned: dict[int | None, Decimal] = {b.category_id: b.amount for b in budgets}
        names: dict[int | None, str] = {b.category_id: b.category.name for b in budgets}

        actual: dict[int | None, Decimal] = {}
        for row in await self._category_totals(start, end, TransactionType.EXPENSE):
            actual[row.category_id] = actual.get(row.category_id, Decimal("0")) + Decimal(
                str(row.total or 0)
            )
        names.update(await self._category_names(set(actual) - set(names)))

        def name(category_id: int | None) -> str:
            return names.get(category_id) or "—"

        ids = sorted(set(planned) | set(actual), key=lambda key: text_key(name(key)))
        rows = [
            BudgetVarianceRow(
                category=name(category_id),
                planned=planned.get(category_id, Decimal("0")),
                actual=actual.get(category_id, Decimal("0")),
                category_id=category_id,
            )
            for category_id in ids
        ]
        rows.sort(key=lambda r: r.actual, reverse=True)
        return BudgetVarianceReport(year=year, month=month, rows=rows)

    async def savings_rate(
        self, months: int = 12, today: datetime.date | None = None
    ) -> list[SavingsRatePoint]:
        """One savings-rate data point per month, oldest → newest.

        The newest is the month ``today`` falls in, which is not over yet.
        """
        cashflow = await self.cashflow_last_n_months(months, today=today)
        return [
            SavingsRatePoint(year=m.year, month=m.month, income=m.income, expenses=m.expenses)
            for m in cashflow
        ]

    async def spending_by_category(
        self,
        start: datetime.date,
        end: datetime.date,
    ) -> SpendingByCategory:
        """Flat ranking of expense categories between [start, end)."""
        rows = await self._sum_by_category(start, end, only_type=TransactionType.EXPENSE)
        ranked = sorted(
            (CategoryAmount(category=r.name or "—", amount=Decimal(str(r.total))) for r in rows),
            key=lambda c: c.amount,
            reverse=True,
        )
        return SpendingByCategory(start=start, end=end, rows=ranked)

    #: How many days back the dashboard's top merchants look.
    RECENT_MERCHANTS_DAYS = 30

    @classmethod
    def recent_merchants_window(cls, today: datetime.date) -> tuple[datetime.date, datetime.date]:
        """The dashboard's window for top merchants: ``(start, end)``, ``end`` exclusive.

        The 30 days up to yesterday. Today is left out, so the card does not change
        while the day's spending is still coming in; ``/reports/top-merchants`` takes
        its window from the caller.
        """
        return today - datetime.timedelta(days=cls.RECENT_MERCHANTS_DAYS), today

    async def top_merchants(
        self,
        start: datetime.date,
        end: datetime.date,
        limit: int = 20,
    ) -> list[MerchantSpend]:
        """Top payees by expense total for the window."""
        result = await self.session.execute(
            select(
                Payee.name.label("name"),
                func.sum(Transaction.amount).label("total"),
                func.count(Transaction.id).label("cnt"),
            )
            .join(Payee, Transaction.payee_id == Payee.id)
            .where(
                Transaction.date >= start,
                Transaction.date < end,
                Transaction.type == TransactionType.EXPENSE,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(Payee.id, Payee.name)
            .order_by(func.sum(Transaction.amount).desc())
            .limit(limit)
        )
        return [
            MerchantSpend(
                name=row.name or "—",
                amount=Decimal(str(row.total)),
                count=int(row.cnt),
            )
            for row in result
        ]

    async def yoy_comparison(
        self,
        year: int,
        basis: TransactionType = TransactionType.EXPENSE,
        today: datetime.date | None = None,
    ) -> YoYComparison:
        """Monthly totals for `year` vs `year - 1`, for the chosen basis.

        For the year ``today`` falls in, the "to date" totals compare its months
        so far with the same months of the year before, not with a whole year.
        """
        today = today or datetime.date.today()
        start = datetime.date(year - 1, 1, 1)
        end = datetime.date(year + 1, 1, 1)

        result = await self.session.execute(
            select(
                extract("year", Transaction.date).label("yr"),
                extract("month", Transaction.date).label("mo"),
                func.sum(Transaction.amount).label("total"),
            )
            .where(
                Transaction.date >= start,
                Transaction.date < end,
                Transaction.type == basis,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by("yr", "mo")
        )

        buckets: dict[tuple[int, int], Decimal] = {}
        for row in result:
            buckets[(int(row.yr), int(row.mo))] = Decimal(str(row.total))

        rows = [
            YoYRow(
                month=m,
                this_year=buckets.get((year, m), Decimal("0.00")),
                last_year=buckets.get((year - 1, m), Decimal("0.00")),
            )
            for m in range(1, 13)
        ]
        return YoYComparison(
            year=year,
            rows=rows,
            basis=basis.value,
            months_compared=today.month if year == today.year else 12,
        )

    async def ytd_summary(
        self, year: int | None = None, today: datetime.date | None = None
    ) -> YTDSummary:
        """Year-to-date income, expenses, net and top spending categories."""
        today = today or datetime.date.today()
        y = year or today.year
        start = datetime.date(y, 1, 1)
        # End is today (inclusive) for the current year, Jan 1 next year for past years.
        end = today + datetime.timedelta(days=1) if y == today.year else datetime.date(y + 1, 1, 1)

        totals = await self.session.execute(
            select(Transaction.type, func.sum(Transaction.amount).label("total"))
            .where(
                Transaction.date >= start,
                Transaction.date < end,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(Transaction.type)
        )
        income = Decimal("0.00")
        expenses = Decimal("0.00")
        for row in totals:
            if row.type == TransactionType.INCOME:
                income = Decimal(str(row.total))
            elif row.type == TransactionType.EXPENSE:
                expenses = Decimal(str(row.total))

        cats = await self._sum_by_category(start, end, only_type=TransactionType.EXPENSE)
        ranked = sorted(
            (CategoryAmount(category=r.name or "—", amount=Decimal(str(r.total))) for r in cats),
            key=lambda c: c.amount,
            reverse=True,
        )
        return YTDSummary(
            year=y,
            income=income,
            expenses=expenses,
            top_expense_categories=ranked[:10],
            start=start,
            end=end - datetime.timedelta(days=1),
        )

    async def largest_transactions(
        self,
        days: int = 90,
        limit: int = 50,
        tx_type: TransactionType | None = None,
    ) -> list[LargeTransaction]:
        """Top-N transactions by absolute amount in the last `days` days."""
        since = datetime.date.today() - datetime.timedelta(days=days)

        stmt = select(Transaction).where(
            Transaction.date >= since,
            Transaction.is_internal_transfer == False,  # noqa: E712
        )
        if tx_type is not None:
            stmt = stmt.where(Transaction.type == tx_type)
        return await self._largest(stmt.order_by(Transaction.amount.desc()).limit(limit))

    async def largest_expenses(
        self, days: int, limit: int, today: datetime.date
    ) -> LargestExpenses:
        """The *limit* largest expenses from *days* days before *today* up to *today*.

        Only what has happened, and only spending: income, transfers, rows dated
        after *today* and personal-loan money (neither income nor expense) are left
        out. Equal amounts come newest first.
        """
        since = today - datetime.timedelta(days=days)
        stmt = (
            select(Transaction)
            .where(
                Transaction.date >= since,
                Transaction.date <= today,
                Transaction.type == TransactionType.EXPENSE,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .order_by(Transaction.amount.desc(), Transaction.date.desc(), Transaction.id.desc())
            .limit(limit)
        )
        return LargestExpenses(start=since, end=today, rows=await self._largest(stmt))

    async def _largest(self, stmt: Select[Transaction]) -> list[LargeTransaction]:
        result = await self.session.execute(
            stmt.options(selectinload(Transaction.account), selectinload(Transaction.category))
        )
        return [
            LargeTransaction(
                date=tx.date,
                account=tx.account.name if tx.account else "—",
                category=tx.category.name if tx.category else "—",
                description=tx.description or "",
                amount=tx.amount,
                type=tx.type,
                id=tx.id,
                account_id=tx.account_id,
            )
            for tx in result.scalars().all()
        ]

    # ── Internal helpers ─────────────────────────────────────────────────────

    async def _loan_flows(
        self, start: datetime.date, end: datetime.date
    ) -> tuple[Decimal, Decimal]:
        """Loan money in ``[start, end)`` as ``(in, out)`` — the part reports exclude."""
        result = await self.session.execute(
            select(Transaction.type, func.sum(Transaction.amount).label("total"))
            .where(
                Transaction.date >= start,
                Transaction.date < end,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.in_(loan_linked_transaction_ids()),
            )
            .group_by(Transaction.type)
        )
        loans_in = Decimal("0.00")
        loans_out = Decimal("0.00")
        for row in result:
            if row.type == TransactionType.INCOME:
                loans_in = Decimal(str(row.total))
            elif row.type == TransactionType.EXPENSE:
                loans_out = Decimal(str(row.total))
        return loans_in, loans_out

    async def _category_totals(
        self,
        start: datetime.date,
        end: datetime.date,
        only_type: TransactionType | None = None,
    ) -> Sequence[Row[int | None, TransactionType, Decimal | None]]:
        """Totals per (category id, flow type) in ``[start, end)``; id None is uncategorised."""
        flow = categorised_flows_selectable()
        stmt = (
            select(
                flow.c.category_id.label("category_id"),
                flow.c.type.label("type"),
                func.sum(flow.c.amount).label("total"),
            )
            .select_from(flow)
            .where(
                flow.c.date >= start,
                flow.c.date < end,
                flow.c.is_internal_transfer == False,  # noqa: E712
                flow.c.transaction_id.not_in(loan_linked_transaction_ids()),
            )
            .group_by(flow.c.category_id, flow.c.type)
        )
        if only_type is not None:
            stmt = stmt.where(flow.c.type == only_type)
        else:
            # Skip TRANSFER in category-based reports — transfers are
            # account-to-account movement, not income or expense.
            stmt = stmt.where(flow.c.type.in_([TransactionType.INCOME, TransactionType.EXPENSE]))
        return (await self.session.execute(stmt)).all()

    async def _category_names(self, ids: set[int | None]) -> dict[int | None, str]:
        wanted = {category_id for category_id in ids if category_id is not None}
        if not wanted:
            return {}
        named = await self.session.execute(
            select(Category.id, Category.name).where(Category.id.in_(wanted))
        )
        return {row.id: row.name for row in named}

    async def _sum_by_category(
        self,
        start: datetime.date,
        end: datetime.date,
        only_type: TransactionType | None = None,
    ) -> list[_CategoryTotal]:
        """Return list of rows with .name (category), .type, .total columns.

        Uncategorised transactions are bucketed under a NULL name row so the
        caller can label them ("—" in the dataclasses).
        """
        grouped = await self._category_totals(start, end, only_type)
        names = await self._category_names({row.category_id for row in grouped})
        # Grouped by id in SQL (names are ciphertext), merged by name here so
        # two categories that share a name still report as one, as before.
        totals: dict[tuple[str | None, TransactionType], Decimal] = {}
        for row in grouped:
            key = (names.get(row.category_id), row.type)
            totals[key] = totals.get(key, Decimal("0")) + Decimal(str(row.total or 0))
        return [_CategoryTotal(name, kind, total) for (name, kind), total in totals.items()]
