# SPDX-License-Identifier: AGPL-3.0-or-later
"""The funds page (``/wizard/safety-funds``): every fund, read for its card.

``ReserveFundService`` keeps a fund and its progress; this says what the card of
each one shows — the colour band, the survival months, the goal's pace line,
the reservoir — so that no page works those out itself. ``KAL-FND``,
``KAL-GOL``, ``KAL-RSV``.
"""

from __future__ import annotations

import builtins
import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.core.reservoir import ReservoirLevel, width_ratio
from kaleta.models.account import Account
from kaleta.models.reserve_fund import ReserveFundKind
from kaleta.schemas.reserve_fund import (
    FundProgressStatus,
    GoalState,
    ReserveFundBoard,
    ReserveFundCard,
    ReserveFundWithProgress,
    ReservoirLevelResponse,
    SpendingTarget,
)
from kaleta.services.reserve_fund_service import GOAL_KIND, ReserveFundService

#: The multipliers the fund form offers (``ReserveFundBase.emergency_multiplier``).
MULTIPLIERS = range(1, 25)

_GOOD = Decimal("1")
_WARNING = Decimal("0.5")


class ReserveFundBoardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.funds = ReserveFundService(session)

    async def board(
        self, *, goals_only: bool = False, today: datetime.date | None = None
    ) -> ReserveFundBoard:
        """The page's funds, live and archived, and the derived-target figures.

        ``goals_only`` is the page's Goals filter. The reservoirs are sized
        against the largest target among the live funds shown.
        """
        every = await self.funds.list_with_progress(today=today, include_archived=True)
        if goals_only:
            every = [f for f in every if f.kind == GOAL_KIND]
        accounts = await self._accounts()
        live = [f for f in every if not f.is_archived]
        largest = max((f.target_amount for f in live), default=Decimal("0"))
        monthly = await self.funds.target_monthly_expense(today=today)
        return ReserveFundBoard(
            funds=[await self._card(f, accounts, largest) for f in live],
            archived=[await self._card(f, accounts, largest) for f in every if f.is_archived],
            monthly_spending=monthly,
            spending_targets=[
                SpendingTarget(months=m, target=ReserveFundService.target_from_monthly(monthly, m))
                for m in MULTIPLIERS
            ],
        )

    async def _accounts(self) -> dict[int, tuple[str, str]]:
        rows = await self.session.execute(select(Account.id, Account.name, Account.currency))
        return {account_id: (name, currency) for account_id, name, currency in rows.all()}

    async def _card(
        self,
        fund: ReserveFundWithProgress,
        accounts: dict[int, tuple[str, str]],
        largest: Decimal,
    ) -> ReserveFundCard:
        account = accounts.get(fund.backing_account_id) if fund.backing_account_id else None
        level = ReservoirLevel.of(
            fund.current_balance, fund.target_amount, available=account is not None
        )
        return ReserveFundCard.model_validate(
            {
                **fund.model_dump(),
                "backing_account_name": account[0] if account else None,
                "currency": account[1] if account else None,
                "percent": round(float(fund.progress_pct) * 100),
                "status": self.status(fund.progress_pct),
                "survival_months": self.survival_months(fund),
                "month_ticks": self.month_ticks(fund),
                "goal_state": self.goal_state(fund),
                "release_account_id": await self._release_account(fund, accounts),
                "reservoir": ReservoirLevelResponse(
                    state=level.state,
                    percent=level.percent,
                    fill=level.fill,
                    width=width_ratio(fund.target_amount, largest),
                ),
            }
        )

    @staticmethod
    def status(progress: Decimal) -> FundProgressStatus:
        """At target, half way there, or below half."""
        if progress >= _GOOD:
            return FundProgressStatus.GOOD
        if progress >= _WARNING:
            return FundProgressStatus.WARNING
        return FundProgressStatus.BAD

    @staticmethod
    def survival_months(fund: ReserveFundWithProgress) -> Decimal | None:
        """The balance in months of ``target / multiplier``, for an emergency fund."""
        multiplier = fund.emergency_multiplier
        if fund.kind != ReserveFundKind.EMERGENCY or not multiplier or fund.target_amount <= 0:
            return None
        chunk = fund.target_amount / Decimal(multiplier)
        return (fund.current_balance / chunk).quantize(Decimal("0.1"))

    @staticmethod
    def month_ticks(fund: ReserveFundWithProgress) -> builtins.list[int]:
        """A tick between every two months of an emergency fund's target."""
        multiplier = fund.emergency_multiplier or 0
        if fund.kind != ReserveFundKind.EMERGENCY or multiplier < 2:
            return []
        return [round(i * 100 / multiplier) for i in range(1, multiplier)]

    @staticmethod
    def goal_state(fund: ReserveFundWithProgress) -> GoalState | None:
        """Reached, due now (no whole month left), or a monthly pace."""
        if fund.kind != GOAL_KIND or fund.target_date is None or fund.monthly_pace is None:
            return None
        if fund.monthly_pace == 0:
            return GoalState.REACHED
        if not fund.months_left:
            return GoalState.DUE_NOW
        return GoalState.PACE

    async def _release_account(
        self, fund: ReserveFundWithProgress, accounts: dict[int, tuple[str, str]]
    ) -> int | None:
        """A live goal's money goes back where its latest contribution came from."""
        if fund.kind != GOAL_KIND or fund.is_archived:
            return None
        source = await self.funds.last_contribution_source(fund.id)
        if source is None or source == fund.backing_account_id or source not in accounts:
            return None
        return source


__all__ = ["MULTIPLIERS", "ReserveFundBoardService"]
