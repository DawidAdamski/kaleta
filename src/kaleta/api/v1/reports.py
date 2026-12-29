# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_member_language, get_session
from kaleta.exceptions import ValidationError
from kaleta.models.transaction import TransactionType
from kaleta.schemas.analysis import (
    BudgetVarianceResponse,
    BudgetVarianceRowResponse,
    CashflowMonthResponse,
    CategoryAmountResponse,
    CategoryShareResponse,
    IncomeStatementResponse,
    LargeExpenseResponse,
    LargestExpensesResponse,
    LoanLineResponse,
    MerchantSpendResponse,
    MoneyFlowLinkResponse,
    MoneyFlowNodeResponse,
    MoneyFlowResponse,
    ReportPeriodResponse,
    SafeToSpendBarResponse,
    SafeToSpendResponse,
    SavingsRateMonthResponse,
    SavingsRateResponse,
    SpendingByCategoryResponse,
    YoYComparisonResponse,
    YoYRowResponse,
    YTDSummaryResponse,
)
from kaleta.services.money_flow_service import FlowMode, MoneyFlowLabels, MoneyFlowService
from kaleta.services.report_service import (
    MAX_REPORT_SPAN_DAYS,
    SAVINGS_RATE_TARGET_PCT,
    ReportService,
)
from kaleta.services.report_window import ReportWindow

_RANGE_422: dict[int | str, dict[str, Any]] = {
    422: {
        "description": f"`end` not after `start`, a range over {MAX_REPORT_SPAN_DAYS} days, "
        "or both `end` and `last` (or neither)"
    }
}
_START = Query(..., description="Range start (inclusive)")
_END = Query(None, description="Range end (exclusive): the day after the last one")
_LAST = Query(None, description="The last day of the range (inclusive), instead of `end`")

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get(
    "/period",
    response_model=ReportPeriodResponse,
    summary="The periods a report offers",
    description=(
        "Where a report's period controls start, and the years they offer: every year "
        "with a transaction, and this year."
    ),
)
async def report_period(session: AsyncSession = Depends(get_session)) -> ReportPeriodResponse:
    periods = await ReportService(session).periods(datetime.date.today())
    return ReportPeriodResponse(
        year=periods.today.year,
        month=periods.today.month,
        start=periods.month_start,
        end=periods.today,
        years=list(periods.years),
    )


@router.get(
    "/cashflow",
    response_model=list[CashflowMonthResponse],
    summary="Cashflow for the last N months",
)
async def report_cashflow(
    months: int = Query(6, ge=1, le=60, description="Number of months including current"),
    session: AsyncSession = Depends(get_session),
) -> list[CashflowMonthResponse]:
    rows = await ReportService(session).cashflow_last_n_months(months)
    return [
        CashflowMonthResponse(
            year=row.year,
            month=row.month,
            income=row.income,
            expenses=row.expenses,
            net=row.net,
            label=row.label,
        )
        for row in rows
    ]


@router.get(
    "/income-statement",
    response_model=IncomeStatementResponse,
    summary="Income statement for a calendar month",
    description=(
        "Income and expenses of the month by category, their totals and the net, and "
        "the personal-loan money that is neither."
    ),
)
async def report_income_statement(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    session: AsyncSession = Depends(get_session),
) -> IncomeStatementResponse:
    stmt = await ReportService(session).income_statement(year, month)
    return IncomeStatementResponse(
        year=stmt.year,
        month=stmt.month,
        income_by_category=[
            CategoryAmountResponse(category=c.category, amount=c.amount)
            for c in stmt.income_by_category
        ],
        expense_by_category=[
            CategoryAmountResponse(category=c.category, amount=c.amount)
            for c in stmt.expense_by_category
        ],
        total_income=stmt.total_income,
        total_expenses=stmt.total_expenses,
        net=stmt.net_income,
        loans=[
            LoanLineResponse(direction=direction, amount=amount)
            for direction, amount in stmt.loan_lines
        ],
    )


@router.get(
    "/money-flow",
    response_model=MoneyFlowResponse,
    summary="Money-flow Sankey graph for a period",
    description=(
        "The graph of a month (`year` and `month`), a year (`year`), or a range of days "
        "(`start` with `end` or `last`). Node labels are in the language of this browser "
        "session (English for a bearer token), unique within the graph: they name the "
        "nodes in a chart. `net` leaves personal-loan money out; `loans` gives it."
    ),
    responses={
        422: {
            "description": "no one period named, `end` not after `start`, or a range over "
            f"{MAX_REPORT_SPAN_DAYS} days"
        }
    },
)
async def report_money_flow(
    year: int | None = Query(None, ge=1970, le=2100, description="The year, or the month's"),
    month: int | None = Query(None, ge=1, le=12, description="The month of `year`"),
    start: datetime.date | None = Query(None, description="Range start (inclusive)"),
    end: datetime.date | None = _END,
    last: datetime.date | None = _LAST,
    top_n: int = Query(12, ge=0, le=100, description="Max categories per side; 0 keeps all"),
    depth: int = Query(1, ge=1, le=2, description="1=top-level, 2=expand expense children"),
    mode: str = Query("budget", pattern="^(budget|accounts)$"),
    language: str = Depends(get_member_language),
    session: AsyncSession = Depends(get_session),
) -> MoneyFlowResponse:
    window = ReportWindow.of(year=year, month=month, start=start, end=end, last=last)
    flow_mode: FlowMode = "accounts" if mode == "accounts" else "budget"
    flow = await MoneyFlowService(session).build(
        window.start,
        window.end,
        top_n=None if top_n == 0 else top_n,
        depth=depth,
        mode=flow_mode,
        labels=MoneyFlowLabels.in_language(language),
    )
    return MoneyFlowResponse(
        nodes=[MoneyFlowNodeResponse(id=n.id, label=n.label, kind=n.kind) for n in flow.nodes],
        links=[
            MoneyFlowLinkResponse(source=lnk.source, target=lnk.target, amount=lnk.amount)
            for lnk in flow.links
        ],
        total_in=flow.total_in,
        total_out=flow.total_out,
        net=flow.net,
        total_transfers=flow.total_transfers,
        period_label=flow.period_label,
        mode=flow.mode,
        outcome=flow.outcome,
        outcome_amount=flow.outcome_amount,
        loans=[
            LoanLineResponse(direction=direction, amount=amount)
            for direction, amount in flow.loan_lines
        ],
    )


@router.get(
    "/spending-by-category",
    response_model=SpendingByCategoryResponse,
    summary="Spending by category for a date range",
    description=(
        "Expense categories ranked by amount from `start` to `last` (both included), "
        "or to the day before `end`, each with its share of the total. Transfers and "
        "loan-linked rows are left out; split rows count per line."
    ),
    responses=_RANGE_422,
)
async def report_spending_by_category(
    start: datetime.date = _START,
    end: datetime.date | None = _END,
    last: datetime.date | None = _LAST,
    session: AsyncSession = Depends(get_session),
) -> SpendingByCategoryResponse:
    window = ReportWindow.of(start=start, end=end, last=last)
    report = await ReportService(session).spending_by_category(window.start, window.end)
    return SpendingByCategoryResponse(
        start=report.start,
        end=report.end,
        last=window.last,
        rows=[
            CategoryShareResponse(
                category=r.category, amount=r.amount, share_pct=report.share_pct(r.amount)
            )
            for r in report.rows
        ],
        total=report.total,
    )


@router.get(
    "/top-merchants",
    response_model=list[MerchantSpendResponse],
    summary="Top payees by spend for a date range",
    description=(
        "Payees ranked by expense total from `start` to `last` (both included), or to "
        "the day before `end`. Only expense rows that have a payee count."
    ),
    responses=_RANGE_422,
)
async def report_top_merchants(
    start: datetime.date = _START,
    end: datetime.date | None = _END,
    last: datetime.date | None = _LAST,
    limit: int = Query(20, ge=1, le=100, description="How many payees to return"),
    session: AsyncSession = Depends(get_session),
) -> list[MerchantSpendResponse]:
    window = ReportWindow.of(start=start, end=end, last=last)
    rows = await ReportService(session).top_merchants(window.start, window.end, limit)
    return [MerchantSpendResponse(name=r.name, amount=r.amount, count=r.count) for r in rows]


@router.get(
    "/budget-variance",
    response_model=BudgetVarianceResponse,
    summary="Budget vs actual for a calendar month",
    description=(
        "Every expense category with a budget or with spending that calendar month, by "
        "actual spend; spending without a category is a row with `category_id` null. "
        "`variance` is planned minus actual (positive is under budget); a category "
        "without a budget has no `variance_pct` or `spent_pct`, and is never over budget."
    ),
)
async def report_budget_variance(
    year: int = Query(..., ge=1970, le=2100),
    month: int = Query(..., ge=1, le=12),
    session: AsyncSession = Depends(get_session),
) -> BudgetVarianceResponse:
    report = await ReportService(session).budget_variance(year, month)
    return BudgetVarianceResponse(
        year=report.year,
        month=report.month,
        rows=[
            BudgetVarianceRowResponse(
                category=r.category,
                category_id=r.category_id,
                planned=r.planned,
                actual=r.actual,
                variance=r.variance,
                variance_pct=r.variance_pct,
                spent_pct=r.spent_pct,
                over_budget=r.over_budget,
            )
            for r in report.rows
        ],
        total_planned=report.total_planned,
        total_actual=report.total_actual,
        over_budget_count=len(report.over_budget_rows),
    )


@router.get(
    "/largest-transactions",
    response_model=LargestExpensesResponse,
    summary="The largest expenses of the last N days",
    description=(
        "The `limit` largest expenses dated from `days` days ago up to today. Income, "
        "transfers, rows dated after today and personal-loan money are left out."
    ),
)
async def report_largest_transactions(
    days: int = Query(90, ge=1, le=366, description="How many days back the window starts"),
    limit: int = Query(50, ge=1, le=100, description="How many expenses to return"),
    session: AsyncSession = Depends(get_session),
) -> LargestExpensesResponse:
    report = await ReportService(session).largest_expenses(days, limit, datetime.date.today())
    return LargestExpensesResponse(
        start=report.start,
        end=report.end,
        rows=[
            LargeExpenseResponse(
                id=row.id,
                date=row.date,
                account_id=row.account_id,
                account=row.account,
                category=row.category,
                description=row.description,
                amount=row.amount,
            )
            for row in report.rows
        ],
    )


@router.get(
    "/ytd",
    response_model=YTDSummaryResponse,
    summary="Year-to-date summary",
    description=(
        "Income, expenses, net, savings rate and the ten largest expense categories "
        "for the year — up to today for the current year. Without `year`, this year. "
        "A category's `share_pct` is its share of all the year's expenses."
    ),
)
async def report_ytd(
    year: int | None = Query(None, ge=1970, le=2100),
    session: AsyncSession = Depends(get_session),
) -> YTDSummaryResponse:
    report = await ReportService(session).ytd_summary(year)
    return YTDSummaryResponse(
        year=report.year,
        income=report.income,
        expenses=report.expenses,
        net=report.net,
        savings_rate_pct=report.savings_rate_pct,
        top_expense_categories=[
            CategoryShareResponse(
                category=c.category, amount=c.amount, share_pct=report.share_pct(c.amount)
            )
            for c in report.top_expense_categories
        ],
        start=report.start,
        end=report.end,
        empty=report.empty,
    )


@router.get(
    "/yoy",
    response_model=YoYComparisonResponse,
    summary="Year-over-year comparison by month",
    description=(
        "Twelve rows, January to December: the year's monthly totals against the "
        "previous year's, on the `expense` or `income` basis."
    ),
    responses={422: {"description": "basis `transfer`"}},
)
async def report_yoy(
    year: int = Query(..., ge=1971, le=2100),
    basis: TransactionType = Query(TransactionType.EXPENSE),
    session: AsyncSession = Depends(get_session),
) -> YoYComparisonResponse:
    if basis == TransactionType.TRANSFER:
        raise ValidationError("basis must be expense or income")
    report = await ReportService(session).yoy_comparison(year, basis)
    return YoYComparisonResponse(
        year=report.year,
        basis=TransactionType(report.basis),
        rows=[
            YoYRowResponse(
                month=r.month,
                this_year=r.this_year,
                last_year=r.last_year,
                delta=r.delta,
                delta_pct=r.delta_pct,
            )
            for r in report.rows
        ],
        total_this_year=report.total_this_year,
        total_last_year=report.total_last_year,
        total_delta=report.total_delta,
        months_compared=report.months_compared,
        this_year_to_date=report.this_year_to_date,
        last_year_same_months=report.last_year_same_months,
        delta_to_date=report.delta_to_date,
        favourable=report.favourable,
        empty=report.empty,
    )


@router.get(
    "/savings-rate",
    response_model=SavingsRateResponse,
    summary="Savings rate of the last N months",
    description=(
        "One row per month, oldest first, ending with this month, which is not over "
        "yet: income, expenses, what was kept, and the rate. `average_pct` is the mean "
        "of the months' rates, where a month without income counts as 0%."
    ),
)
async def report_savings_rate(
    months: int = Query(12, ge=1, le=60, description="Number of months including this one"),
    session: AsyncSession = Depends(get_session),
) -> SavingsRateResponse:
    points = await ReportService(session).savings_rate(months)
    last = len(points) - 1
    return SavingsRateResponse(
        months=[
            SavingsRateMonthResponse(
                year=p.year,
                month=p.month,
                income=p.income,
                expenses=p.expenses,
                savings=p.savings,
                rate_pct=p.rate_pct,
                meets_target=p.meets_target(SAVINGS_RATE_TARGET_PCT),
                in_progress=index == last,
            )
            for index, p in enumerate(points)
        ],
        target_pct=SAVINGS_RATE_TARGET_PCT,
        average_pct=ReportService.average_savings_rate_pct(points),
        empty=all(p.empty for p in points),
    )


@router.get(
    "/safe-to-spend",
    response_model=SafeToSpendResponse,
    summary="Safe to spend this month",
    description=(
        "For the month `as_of` falls in (today by default): posted income, minus "
        "planned expenses and subscription charges still due from `as_of`, minus what "
        "is already spent — in total and per remaining day, today included. `bar` is "
        "the three shares the dashboard draws, each clamped at zero."
    ),
)
async def report_safe_to_spend(
    as_of: datetime.date | None = Query(None, description="Reference day; today if left out"),
    session: AsyncSession = Depends(get_session),
) -> SafeToSpendResponse:
    report = await ReportService(session).safe_to_spend(today=as_of)
    return SafeToSpendResponse(
        as_of=report.today,
        income=report.income,
        committed=report.committed,
        spent=report.spent,
        free=report.free,
        days_left=report.days_left,
        per_day=report.per_day,
        trailing_avg_per_day=report.trailing_avg_per_day,
        spendable=report.spendable,
        bar=None
        if (bar := report.bar) is None
        else SafeToSpendBarResponse(
            committed_pct=bar.committed_pct,
            spent_pct=bar.spent_pct,
            free_pct=bar.free_pct,
            free_shown=bar.free_shown,
        ),
    )
