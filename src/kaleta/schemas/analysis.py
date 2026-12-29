# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.transaction import TransactionType


class NetWorthSnapshotResponse(BaseModel):
    """Current net-worth totals for headless analysis."""

    model_config = ConfigDict(from_attributes=True)

    total_assets: Decimal
    total_liabilities: Decimal
    net_worth: Decimal
    #: Holdings' value in the default currency, already inside ``total_assets`` (ADR-40).
    total_investments: Decimal = Decimal("0")
    default_currency: str
    prev_month_net_worth: Decimal | None = None
    has_unknown_rates: bool = False


class CashflowMonthResponse(BaseModel):
    year: int
    month: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    label: str


class CategoryAmountResponse(BaseModel):
    category: str
    amount: Decimal


class LoanLineResponse(BaseModel):
    direction: Literal["out", "in"] = Field(
        description="`out`: lent or repaid; `in`: borrowed or paid back to you"
    )
    amount: Decimal


class IncomeStatementResponse(BaseModel):
    year: int
    month: int
    income_by_category: list[CategoryAmountResponse] = Field(default_factory=list)
    expense_by_category: list[CategoryAmountResponse] = Field(default_factory=list)
    total_income: Decimal
    total_expenses: Decimal
    net: Decimal
    loans: list[LoanLineResponse] = Field(
        default_factory=list,
        description="Personal-loan money of the month, which is neither income nor expense: "
        "lent first, a direction with none left out",
    )


class ReportPeriodResponse(BaseModel):
    """What a report's period controls offer, and where they start."""

    year: int = Field(description="This year")
    month: int = Field(description="This month, 1 to 12")
    start: datetime.date = Field(description="The first day of this month")
    end: datetime.date = Field(description="Today; with `start`, the range a report opens on")
    years: list[int] = Field(description="Every year with a transaction, and this year")


class MoneyFlowNodeResponse(BaseModel):
    id: str
    label: str
    kind: str


class MoneyFlowLinkResponse(BaseModel):
    source: str
    target: str
    amount: Decimal


class MoneyFlowResponse(BaseModel):
    nodes: list[MoneyFlowNodeResponse] = Field(default_factory=list)
    links: list[MoneyFlowLinkResponse] = Field(default_factory=list)
    total_in: Decimal
    total_out: Decimal
    net: Decimal
    total_transfers: Decimal = Decimal("0")
    period_label: str
    mode: str = "budget"
    outcome: Literal["surplus", "deficit"] = Field(
        description="`surplus` when `net` is nothing or more, else `deficit` (covered from "
        "savings)",
    )
    outcome_amount: Decimal = Field(description="`net` without its sign")
    loans: list[LoanLineResponse] = Field(
        description="Personal-loan money of the period, which is neither income nor expense "
        "and so not in `net`, though it moves the surplus or deficit node: lent first, a "
        "direction with none left out",
    )


class CategoryShareResponse(BaseModel):
    category: str
    amount: Decimal
    #: This category's share of the period's total spend, 0–100, unrounded.
    share_pct: Decimal


class SpendingByCategoryResponse(BaseModel):
    start: datetime.date
    end: datetime.date = Field(description="The day after the last one (exclusive)")
    last: datetime.date = Field(description="The last day included")
    rows: list[CategoryShareResponse]
    total: Decimal


class MerchantSpendResponse(BaseModel):
    name: str
    amount: Decimal
    count: int


class BudgetVarianceRowResponse(BaseModel):
    category: str
    category_id: int | None = Field(description="The category; null for spending without one")
    planned: Decimal
    actual: Decimal
    #: Planned minus actual: positive is under budget.
    variance: Decimal
    variance_pct: Decimal | None
    #: Actual as a percentage of planned; 115 means 15% over.
    spent_pct: Decimal | None
    over_budget: bool


class BudgetVarianceResponse(BaseModel):
    year: int
    month: int
    rows: list[BudgetVarianceRowResponse]
    total_planned: Decimal
    total_actual: Decimal
    over_budget_count: int = Field(description="How many rows spent past a plan above zero")


class LargeExpenseResponse(BaseModel):
    id: int = Field(description="The transaction")
    date: datetime.date
    account_id: int
    account: str
    category: str = Field(description="Its name; `—` when the expense has none")
    description: str
    amount: Decimal


class LargestExpensesResponse(BaseModel):
    """The largest expenses of a window, largest first; equal amounts newest first."""

    start: datetime.date = Field(description="The first day of the window")
    end: datetime.date = Field(description="The last day of the window: today")
    rows: list[LargeExpenseResponse]


class YTDSummaryResponse(BaseModel):
    year: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    savings_rate_pct: Decimal | None
    #: ``share_pct`` is a share of all the period's expenses, not of the ten listed.
    top_expense_categories: list[CategoryShareResponse]
    start: datetime.date = Field(description="The first day summed: 1 January")
    end: datetime.date = Field(
        description="The last day summed: today for this year, 31 December for another"
    )
    empty: bool = Field(description="No income and no expense in the period")


class YoYRowResponse(BaseModel):
    month: int
    this_year: Decimal
    last_year: Decimal
    delta: Decimal
    delta_pct: Decimal | None


class YoYComparisonResponse(BaseModel):
    year: int
    basis: TransactionType
    rows: list[YoYRowResponse]
    total_this_year: Decimal
    total_last_year: Decimal
    total_delta: Decimal
    months_compared: int = Field(
        description=(
            "The months the `to date` figures cover, from January: 12 for a past year, "
            "up to this month (not over yet) for this year"
        )
    )
    this_year_to_date: Decimal
    last_year_same_months: Decimal
    delta_to_date: Decimal
    favourable: bool | None = Field(
        description=(
            "Whether `delta_to_date` is good news: less spent on the expense basis, more "
            "earned on the income basis. Null when nothing changed"
        )
    )
    empty: bool = Field(description="Nothing on this basis in either year")


class SavingsRateMonthResponse(BaseModel):
    year: int
    month: int
    income: Decimal
    expenses: Decimal
    savings: Decimal
    rate_pct: Decimal | None = Field(
        description="Savings as a share of income, in %; null in a month without income"
    )
    meets_target: bool = Field(description="Kept at least `target_pct` of income")
    in_progress: bool = Field(description="This month, which is not over yet")


class SavingsRateResponse(BaseModel):
    months: list[SavingsRateMonthResponse]
    target_pct: Decimal = Field(description="The share of income a month should keep")
    average_pct: Decimal = Field(
        description="The mean of the months' rates; a month without income counts as 0%"
    )
    empty: bool = Field(description="No income and no expense in any of the months")


class SafeToSpendBarResponse(BaseModel):
    """The safe-to-spend bar: three shares in percent that add up to 100."""

    committed_pct: Decimal
    spent_pct: Decimal
    free_pct: Decimal
    free_shown: Decimal = Field(description="The free money the bar shows: 0 when overspent")


class SafeToSpendResponse(BaseModel):
    as_of: datetime.date
    income: Decimal
    committed: Decimal
    spent: Decimal
    free: Decimal
    days_left: int
    per_day: Decimal
    trailing_avg_per_day: Decimal
    spendable: bool
    bar: SafeToSpendBarResponse | None = Field(
        default=None, description="None when nothing came in, is due or was spent"
    )
