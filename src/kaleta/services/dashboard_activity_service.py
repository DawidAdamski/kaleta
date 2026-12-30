# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the dashboard's activity cards show: their windows, their limits, their rules.

Each card asks on its own (``/api/v1/dashboard/...``), so a slow one holds up no other.
The figures come from the services that own them; this class only says which window
and how many rows a card takes, and how a row reads.
"""

from __future__ import annotations

import builtins
import datetime
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.dashboard_activity import VarianceSeverity
from kaleta.schemas.payment_calendar import Direction
from kaleta.schemas.wizard_actions import ActionItem
from kaleta.services.planned_transaction_service import (
    PlannedOccurrence,
    PlannedTransactionService,
)
from kaleta.services.report_service import (
    BudgetVarianceRow,
    LargestExpenses,
    MerchantSpend,
    ReportService,
)
from kaleta.services.wizard_action_service import WizardActionService

__all__ = [
    "ActionItems",
    "DashboardActivityService",
    "MerchantWindow",
    "UpcomingWindow",
    "VarianceMonth",
    "VarianceRow",
]


@dataclass(frozen=True, slots=True)
class ActionItems:
    """The items a card shows, and how many there are in all."""

    shown: builtins.list[ActionItem]
    total: int

    @property
    def more(self) -> int:
        return self.total - len(self.shown)


@dataclass(frozen=True, slots=True)
class VarianceRow:
    row: BudgetVarianceRow
    spent_pct: int
    severity: VarianceSeverity


@dataclass(frozen=True, slots=True)
class VarianceMonth:
    year: int
    month: int
    has_budgets: bool
    rows: builtins.list[VarianceRow]
    #: Categories with a plan above zero this month, and how many of them went past it.
    budgeted_count: int
    over_count: int


@dataclass(frozen=True, slots=True)
class MerchantWindow:
    start: datetime.date
    last: datetime.date
    rows: builtins.list[MerchantSpend]


@dataclass(frozen=True, slots=True)
class UpcomingWindow:
    start: datetime.date
    end: datetime.date
    rows: builtins.list[PlannedOccurrence]


class DashboardActivityService:
    """The rules of the activity cards, one method per card."""

    #: "Needs attention" lists this many; the rest is a "+N more".
    ACTION_ITEMS_SHOWN = 12
    #: Budget variances lists this many categories past their plan.
    VARIANCE_ROWS_SHOWN = 5
    #: From this share of plan a category is severely over (artboard 1c: 115% and
    #: 139% read as expense, 106% as warning).
    SEVERE_SPENT_PCT = Decimal("110")
    MERCHANTS_SHOWN = 5
    LARGEST_DAYS = 30
    LARGEST_SHOWN = 5
    UPCOMING_DAYS = 14
    UPCOMING_SHOWN = 6
    RECENT_SHOWN = 10

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def action_items(self, dismissed: Iterable[str], *, today: datetime.date) -> ActionItems:
        """What needs attention, most urgent first, without dismissed suggestions."""
        items = await WizardActionService(self.session).visible_items(dismissed, today=today)
        return ActionItems(shown=items[: self.ACTION_ITEMS_SHOWN], total=len(items))

    @staticmethod
    def message_params(item: ActionItem) -> dict[str, str | int]:
        """The values of an item's line, its ``count`` among them."""
        params: dict[str, str | int] = dict(item.params)
        if item.count is not None:
            params["count"] = item.count
        return params

    async def budget_variance(self, *, today: datetime.date) -> VarianceMonth:
        """This calendar month's categories past their plan, by actual spend."""
        report = await ReportService(self.session).budget_variance(today.year, today.month)
        return VarianceMonth(
            year=report.year,
            month=report.month,
            has_budgets=bool(report.rows),
            rows=[
                self._variance_row(row)
                for row in report.over_budget_rows[: self.VARIANCE_ROWS_SHOWN]
            ],
            budgeted_count=sum(1 for row in report.rows if row.planned > 0),
            over_count=len(report.over_budget_rows),
        )

    def _variance_row(self, row: BudgetVarianceRow) -> VarianceRow:
        spent = row.spent_pct if row.spent_pct is not None else Decimal("0")
        return VarianceRow(
            row=row,
            spent_pct=int(spent.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)),
            severity=(
                VarianceSeverity.SEVERE
                if row.is_severely_over(self.SEVERE_SPENT_PCT)
                else VarianceSeverity.WARNING
            ),
        )

    async def top_merchants(self, *, today: datetime.date) -> MerchantWindow:
        """The payees paid most in the 30 days up to yesterday."""
        start, end = ReportService.recent_merchants_window(today)
        rows = await ReportService(self.session).top_merchants(
            start, end, limit=self.MERCHANTS_SHOWN
        )
        return MerchantWindow(start=start, last=end - datetime.timedelta(days=1), rows=rows)

    async def largest_expenses(self, *, today: datetime.date) -> LargestExpenses:
        """The five largest expenses of the last 30 days, as the report counts them."""
        return await ReportService(self.session).largest_expenses(
            self.LARGEST_DAYS, self.LARGEST_SHOWN, today
        )

    async def upcoming(self, *, today: datetime.date) -> UpcomingWindow:
        """Unposted occurrences of active plans from today to 14 days ahead."""
        end = today + datetime.timedelta(days=self.UPCOMING_DAYS)
        occurrences = await PlannedTransactionService(self.session).get_occurrences(
            today, end, account_id=None, active_only=True, exclude_posted=True
        )
        return UpcomingWindow(start=today, end=end, rows=occurrences[: self.UPCOMING_SHOWN])

    @staticmethod
    def large_expense_label(description: str, category: str) -> str:
        """A large expense is named by its description, or by its category without one."""
        return description or category

    @staticmethod
    def tone_of(tx: Transaction) -> Direction:
        """A row's colour by its type: a transfer leg is neither, whichever way it went.

        A zero moved nothing, so it is neither too (``signed_amount_class`` of the
        NiceGUI widget, KAL-TXN-006).
        """
        if tx.amount == 0 or tx.type == TransactionType.TRANSFER:
            return "flat"
        return "in" if tx.type == TransactionType.INCOME else "out"

    async def recent(self) -> builtins.list[Transaction]:
        """The ten latest transactions, without paired internal transfers."""
        return await ReportService(self.session).recent_transactions(self.RECENT_SHOWN)
