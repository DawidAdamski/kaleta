# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the Budget Builder page reads and sends: a year's plan beside the rows pulled
from other pages, the totals of its sections, the diff before Apply, and Apply.

The figures are here, not in the page: a pulled row's year is its month times 12, and a
section's total is its typed lines plus its pulled rows for the year.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.i18n.catalog import translate
from kaleta.models.category import CategoryType
from kaleta.schemas.wizard_projections import BudgetBuilderProjection, PulledRow
from kaleta.schemas.yearly_plan import (
    BudgetBuilderResponse,
    BudgetDiffResponse,
    PlanTotals,
    PlanTotalsRequest,
    PulledLine,
    PulledLines,
    SectionTotal,
    YearlyPlanApplied,
    YearlyPlanPayload,
)
from kaleta.services.category_service import CategoryService
from kaleta.services.wizard_projection_service import WizardProjectionService
from kaleta.services.yearly_plan_service import YearlyPlanService

_MONTHS = Decimal(12)


def _yearly(row: PulledRow) -> Decimal:
    return row.amount * _MONTHS


def _section(typed: Iterable[Decimal], pulled: list[PulledRow]) -> SectionTotal:
    pulled_sum = sum((_yearly(row) for row in pulled), Decimal("0.00"))
    total = sum(typed, Decimal("0.00")) + pulled_sum
    return SectionTotal(pulled=pulled_sum if pulled else None, total=total)


def _totals(
    plan: YearlyPlanPayload | PlanTotalsRequest, projection: BudgetBuilderProjection
) -> PlanTotals:
    return PlanTotals(
        income=_section((x.amount for x in plan.income_lines), projection.income),
        fixed=_section((x.amount for x in plan.fixed_lines), projection.fixed),
        variable=_section((x.amount for x in plan.variable_lines), projection.variable),
        # The page edits no reserve lines; their section shows the funds only.
        reserves=_section((), projection.reserves),
    )


def _line(row: PulledRow, language: str) -> PulledLine:
    label = translate(language, row.label_key, **row.params) if row.label_key else row.label
    cadence = translate(language, row.cadence_key, **row.params) if row.cadence_key else row.cadence
    return PulledLine(
        source_kind=row.source_kind,
        source_id=row.source_id,
        label=label,
        monthly_amount=row.amount,
        yearly_amount=_yearly(row),
        cadence=cadence,
        href=row.href,
    )


def _lines(projection: BudgetBuilderProjection, language: str) -> PulledLines:
    return PulledLines(
        income=[_line(row, language) for row in projection.income],
        fixed=[_line(row, language) for row in projection.fixed],
        variable=[_line(row, language) for row in projection.variable],
        reserves=[_line(row, language) for row in projection.reserves],
    )


class BudgetBuilderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.plans = YearlyPlanService(session)
        self.projections = WizardProjectionService(session)

    async def read(self, year: int, *, language: str) -> BudgetBuilderResponse:
        plan = await self.plans.get_payload(year)
        projection = await self.projections.get_budget_builder_sources(year)
        options = await CategoryService(self.session).list_options(type=CategoryType.EXPENSE)
        return BudgetBuilderResponse(
            plan=plan,
            pulled=_lines(projection, language),
            totals=_totals(plan, projection),
            default_category_id=options[0].id if options else None,
        )

    async def totals(self, plan: PlanTotalsRequest) -> PlanTotals:
        """The totals of a plan as it is being edited, before it is applied."""
        projection = await self.projections.get_budget_builder_sources(plan.year)
        return _totals(plan, projection)

    async def diff(self, plan: YearlyPlanPayload) -> BudgetDiffResponse:
        """What Apply would write. Writes nothing."""
        await self.plans.check_categories(plan)
        diff = await self.plans.diff(plan)
        return BudgetDiffResponse(**diff.model_dump(), outcome=self.plans.outcome(diff))

    async def apply(self, plan: YearlyPlanPayload) -> YearlyPlanApplied:
        written = await self.plans.apply(plan)
        return YearlyPlanApplied(plan=await self.plans.get_payload(plan.year), written=written)


__all__ = ["BudgetBuilderService"]
