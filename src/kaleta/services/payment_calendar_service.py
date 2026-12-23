# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Payment Calendar's month: what each day comes to, what is late, what can be posted.

The page used to compute all of this itself, from three reads (the month grid
of planned occurrences, the projected subscription charges and the skipped
occurrences). It is here instead, so that any client reads one answer and the
rules about money and dates are made once, against the server's today.
"""

from __future__ import annotations

import builtins
import calendar
import datetime
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.core.cadence import CadenceUnit, CalendarCadence
from kaleta.exceptions import ValidationError
from kaleta.models.account import Account
from kaleta.models.subscription import Subscription
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.wizard_projections import SubscriptionCharge
from kaleta.services.day_totals import DayTotals
from kaleta.services.planned_transaction_service import (
    DEFAULT_OVERDUE_DAYS,
    MAX_OVERDUE_DAYS,
    DayAggregate,
    PlannedOccurrence,
    PlannedTransactionService,
    overdue_window_days,
)
from kaleta.services.wizard_projection_service import WizardProjectionService

__all__ = [
    "DEFAULT_OVERDUE_DAYS",
    "DOT_CAP",
    "MAX_OVERDUE_DAYS",
    "CalendarDay",
    "CalendarMonth",
    "ChargeSource",
    "DayMarks",
    "Direction",
    "PaymentCalendarService",
]

#: How many dots fit in a cell before the rest become a "+N" tail. Eight is what
#: a cell holds at the narrowest column width without wrapping to a second row.
DOT_CAP = 8

#: Which way an item moves money: in, out, or between the member's own accounts.
Direction = Literal["in", "out", "flat"]


def direction_of(kind: TransactionType) -> Direction:
    """An income comes in, an expense goes out, a transfer stays in the family."""
    if kind == TransactionType.INCOME:
        return "in"
    if kind == TransactionType.EXPENSE:
        return "out"
    return "flat"


def signed_amount(occurrence: PlannedOccurrence) -> Decimal:
    """Income plus, expense minus, a transfer unsigned: read by its kind, not its sign."""
    amount = abs(occurrence.amount)
    return -amount if occurrence.type == TransactionType.EXPENSE else amount


@dataclass(frozen=True, slots=True)
class DayMarks:
    """What one day cell draws: a net figure, and one dot per thing happening.

    A transfer is drawn flat, not as an outflow: the day's totals count it in
    neither direction. Projected subscription charges are flat too: they are
    the only items in the cell that cannot be posted.
    """

    net: Decimal
    dots: tuple[Direction, ...]
    overflow: int

    @classmethod
    def of(
        cls,
        cell: DayAggregate | None,
        charges: Sequence[SubscriptionCharge],
        *,
        cap: int = DOT_CAP,
    ) -> DayMarks:
        dots: builtins.list[Direction] = [
            direction_of(occ.type) for occ in (cell.occurrences if cell else ())
        ]
        dots.extend("flat" for _ in charges)
        return cls(
            net=DayTotals.net(cell, charges),
            dots=tuple(dots[:cap]),
            overflow=max(0, len(dots) - cap),
        )


@dataclass(frozen=True, slots=True)
class ChargeSource:
    """Where a subscription's charges come from and how often they renew.

    A subscription stores no account: the one shown is the account its newest
    charge left from, read as the newest expense to the subscription's payee.
    """

    account_name: str | None
    cadence_unit: CadenceUnit
    cadence_count: int


@dataclass(frozen=True, slots=True)
class CalendarDay:
    """One day of the month, with everything the cell and the day panel show."""

    date: datetime.date
    is_today: bool
    incoming: Decimal
    outgoing: Decimal
    marks: DayMarks
    occurrences: builtins.list[PlannedOccurrence]
    charges: builtins.list[SubscriptionCharge]
    skipped: builtins.list[PlannedOccurrence]


@dataclass(frozen=True, slots=True)
class CalendarMonth:
    """A month of the calendar, as of ``today``."""

    year: int
    month: int
    today: datetime.date
    days: builtins.list[CalendarDay]
    overdue: builtins.list[PlannedOccurrence]
    total_in: Decimal
    total_out: Decimal
    #: Per subscription id, for every charge on the month's days.
    charge_sources: dict[int, ChargeSource] = field(default_factory=dict)

    @property
    def total_net(self) -> Decimal:
        return self.total_in - self.total_out

    @property
    def leading_blanks(self) -> int:
        """Empty cells before the 1st, in a week that starts on Monday."""
        return datetime.date(self.year, self.month, 1).weekday()

    @property
    def trailing_blanks(self) -> int:
        """Empty cells after the last day, to close its week."""
        return (7 - (self.leading_blanks + len(self.days)) % 7) % 7

    @property
    def previous(self) -> tuple[int, int]:
        return (self.year, self.month - 1) if self.month > 1 else (self.year - 1, 12)

    @property
    def next(self) -> tuple[int, int]:
        return (self.year, self.month + 1) if self.month < 12 else (self.year + 1, 1)


class PaymentCalendarService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._planned = PlannedTransactionService(session)

    @staticmethod
    def overdue_days(stored: object) -> int:
        """The window a member set in Settings; 30 when it is missing, zero or nonsense."""
        return overdue_window_days(stored)

    @staticmethod
    def actually_overdue(
        occurrences: Sequence[PlannedOccurrence], today: datetime.date
    ) -> builtins.list[PlannedOccurrence]:
        """The ones that are late by the real today, oldest first.

        ``grid_for_month`` windows its overdue bucket against the browsed
        month, not against today: paged one month ahead, that window lies in
        the future, where nothing can be late yet.
        """
        return sorted((o for o in occurrences if o.date < today), key=lambda o: o.date)

    async def month(
        self,
        year: int,
        month: int,
        *,
        today: datetime.date,
        overdue_days: int = DEFAULT_OVERDUE_DAYS,
    ) -> CalendarMonth:
        """The month's days, its totals and the overdue items, in three reads."""
        first = datetime.date(year, month, 1)
        last = datetime.date(year, month, calendar.monthrange(year, month)[1])
        grid = await self._planned.grid_for_month(year, month, overdue_window_days=overdue_days)
        projection = await WizardProjectionService(self._session).get_payment_calendar_sources(
            first, last
        )
        skipped = await self._planned.skipped_between(first, last)

        charges_by_day: dict[datetime.date, builtins.list[SubscriptionCharge]] = {}
        for charge in projection.subscription_charges:
            charges_by_day.setdefault(charge.date, []).append(charge)
        skipped_by_day: dict[datetime.date, builtins.list[PlannedOccurrence]] = {}
        for occ in skipped:
            skipped_by_day.setdefault(occ.date, []).append(occ)

        days: builtins.list[CalendarDay] = []
        for number in range(1, last.day + 1):
            day = datetime.date(year, month, number)
            cell = grid.days.get(day)
            charges = charges_by_day.get(day, [])
            days.append(
                CalendarDay(
                    date=day,
                    is_today=day == today,
                    incoming=DayTotals.incoming(cell),
                    outgoing=DayTotals.outgoing(cell, charges),
                    marks=DayMarks.of(cell, charges),
                    occurrences=builtins.list(cell.occurrences) if cell else [],
                    charges=charges,
                    skipped=skipped_by_day.get(day, []),
                )
            )
        # The month's totals are the planned ones: subscription charges are
        # projections, counted in the days but not here (as the page always did).
        return CalendarMonth(
            year=year,
            month=month,
            today=today,
            days=days,
            overdue=self.actually_overdue(grid.overdue, today),
            total_in=grid.total_inflow(),
            total_out=grid.total_outflow(),
            charge_sources=await self.charge_sources(
                {charge.subscription_id for charge in projection.subscription_charges}
            ),
        )

    async def charge_sources(self, subscription_ids: set[int]) -> dict[int, ChargeSource]:
        """The account and the renewal step of each of these subscriptions, in three reads."""
        if not subscription_ids:
            return {}
        subs = (
            await self._session.execute(
                select(Subscription.id, Subscription.payee_id, Subscription.cadence_days).where(
                    Subscription.id.in_(subscription_ids)
                )
            )
        ).all()
        payee_ids = {payee_id for _, payee_id, _ in subs if payee_id is not None}
        account_of_payee: dict[int, int] = {}
        if payee_ids:
            newest = (
                select(Transaction.payee_id, Transaction.account_id)
                .where(
                    Transaction.payee_id.in_(payee_ids),
                    Transaction.type == TransactionType.EXPENSE,
                    Transaction.is_internal_transfer.is_(False),
                )
                .ext(distinct_on(Transaction.payee_id))
                .order_by(Transaction.payee_id, Transaction.date.desc(), Transaction.id.desc())
            )
            account_of_payee = {
                payee_id: account_id
                for payee_id, account_id in (await self._session.execute(newest)).all()
                if payee_id is not None
            }
        names: dict[int, str] = {}
        if account_of_payee:
            rows = await self._session.execute(
                select(Account.id, Account.name).where(
                    Account.id.in_(set(account_of_payee.values()))
                )
            )
            names = {int(account_id): str(name) for account_id, name in rows.all()}
        sources: dict[int, ChargeSource] = {}
        for sub_id, payee_id, cadence_days in subs:
            # The anchor does not matter: only the step is read.
            cadence = CalendarCadence.from_days(cadence_days, datetime.date.min)
            account_id = account_of_payee.get(payee_id) if payee_id is not None else None
            sources[sub_id] = ChargeSource(
                account_name=names.get(account_id) if account_id is not None else None,
                cadence_unit=cadence.unit,
                cadence_count=cadence.count,
            )
        return sources

    async def post(
        self,
        wanted: Sequence[tuple[int, datetime.date]],
        *,
        today: datetime.date,
    ) -> builtins.list[Transaction]:
        """Post exactly these occurrences, all of them or none.

        Each must be an occurrence of its plan and due: dated today or earlier.
        A refusal of one refuses the lot, before anything is written.
        """
        occurrences: builtins.list[PlannedOccurrence] = []
        for planned_id, occurrence_date in dict.fromkeys(wanted):
            occurrence = await self._planned.require_occurrence(planned_id, occurrence_date)
            if occurrence_date > today:
                raise ValidationError(
                    f"{occurrence_date.isoformat()} is not due yet",
                    message_key="errors.planned_transaction.not_due",
                    params={"date": occurrence_date.isoformat()},
                )
            occurrences.append(occurrence)
        return await self._planned.post_occurrences(occurrences)

    async def post_due(
        self, *, today: datetime.date, lookback_days: int = DEFAULT_OVERDUE_DAYS
    ) -> builtins.list[Transaction]:
        """Post every unposted occurrence of an active plan in the window, all or none."""
        due = await self._planned.get_occurrences(
            today - datetime.timedelta(days=lookback_days),
            today,
            active_only=True,
            exclude_posted=True,
        )
        return await self._planned.post_occurrences(due)
