# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cashflow and balance forecasting service."""

from __future__ import annotations

import asyncio
import copy
import datetime
import enum
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.tenant_context import current_tenant
from kaleta.exceptions import ForecastUnavailableError, NotFoundError
from kaleta.models.account import Account
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.services.account_service import AccountService
from kaleta.services.forecasters import active_forecaster_model, get_forecaster
from kaleta.services.loan_links import loan_linked_transaction_ids
from kaleta.services.text_order import by_name

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.engine import Row

    from kaleta.services.planned_transaction_service import PlannedOccurrence

logger = logging.getLogger(__name__)

ForecastRow = tuple[datetime.date, float, float, float]


@dataclass(frozen=True)
class _ForecastCacheKey:
    account_id: int | None
    horizon_days: int
    history_days: int
    model: str
    #: The family's schema: the cache is process-wide, and two families share
    #: account ids (and "All Accounts"). ``None`` in the single-family layout.
    schema: str | None = None
    #: The day the history ends. A forecast is kept for the day: tomorrow's starts
    #: a day later, and yesterday's no longer reaches 30 days ahead.
    day: datetime.date | None = None


_forecast_cache: dict[_ForecastCacheKey, list[ForecastRow]] = {}


def clear_forecast_cache() -> None:
    """Clear the in-memory forecast cache (used in tests)."""
    _forecast_cache.clear()


@dataclass
class ForecastPoint:
    date: datetime.date
    value: float
    lower: float
    upper: float
    is_forecast: bool


@dataclass
class ForecastResult:
    account_name: str
    points: list[ForecastPoint]
    insufficient_data: bool = False
    planned_occurrences: list[PlannedOccurrence] = field(default_factory=list)
    forecaster_model: str = "prophet"
    #: The history was long enough, and the model still gave no answer (Prophet
    #: failed). ``insufficient_data`` is set as well, so older readers see no
    #: forecast; the Forecast page says that the model, not the history, failed.
    model_failed: bool = False

    @property
    def historical(self) -> list[ForecastPoint]:
        return [p for p in self.points if not p.is_forecast]

    @property
    def forecast(self) -> list[ForecastPoint]:
        return [p for p in self.points if p.is_forecast]

    @property
    def predicted_balance_30d(self) -> float | None:
        target = datetime.date.today() + datetime.timedelta(days=30)
        candidates = [p for p in self.forecast if p.date >= target]
        return candidates[0].value if candidates else None


class ForecastPreset(enum.StrEnum):
    """Which band of the forecast interval to treat as the expected path."""

    CONSERVATIVE = "conservative"  # worst-case lean — closer to lower band
    BASELINE = "baseline"  # point estimate (yhat)
    OPTIMISTIC = "optimistic"  # best-case lean — closer to upper band


# How strongly each preset pulls the central `value` toward the nearer band.
# 0 = pure yhat, 1 = pure band.
_PRESET_BLEND = {
    ForecastPreset.CONSERVATIVE: 0.5,
    ForecastPreset.BASELINE: 0.0,
    ForecastPreset.OPTIMISTIC: 0.5,
}


@dataclass
class ScenarioShift:
    """One-off cash event to overlay on the forecast ('what-if').

    Positive amounts add to balance (windfall, raise), negative subtract
    (big purchase, emergency). The shift is applied cumulatively from
    `date` onward so downstream points reflect it too.
    """

    label: str
    date: datetime.date
    amount: float


def apply_preset(result: ForecastResult, preset: ForecastPreset) -> ForecastResult:
    """Return a copy of `result` with forecast `value` shifted by preset blend.

    Baseline is a pass-through. Conservative / Optimistic blend toward the
    lower / upper prediction interval respectively. Historical points and
    the intervals themselves are left untouched.
    """
    if preset is ForecastPreset.BASELINE:
        return result

    weight = _PRESET_BLEND[preset]
    out = copy.deepcopy(result)
    for p in out.points:
        if not p.is_forecast:
            continue
        band = p.lower if preset is ForecastPreset.CONSERVATIVE else p.upper
        p.value = round(p.value + weight * (band - p.value), 2)
    return out


def apply_scenarios(
    result: ForecastResult,
    shifts: list[ScenarioShift],
) -> ForecastResult:
    """Return a copy of `result` with cumulative scenario deltas applied.

    Each shift alters `value`, `lower`, and `upper` for every forecast point
    on or after its date. Shifts stack.
    """
    if not shifts:
        return result

    out = copy.deepcopy(result)
    deltas: dict[datetime.date, float] = {}
    for s in shifts:
        deltas[s.date] = deltas.get(s.date, 0.0) + s.amount

    cumulative = 0.0
    for p in out.points:
        if not p.is_forecast:
            continue
        cumulative += deltas.get(p.date, 0.0)
        if cumulative:
            p.value = round(p.value + cumulative, 2)
            p.lower = round(p.lower + cumulative, 2)
            p.upper = round(p.upper + cumulative, 2)
    return out


def default_scenario_date(
    result: ForecastResult | None, today: datetime.date | None = None
) -> datetime.date | None:
    """A date a scenario can be offered that will actually move the line.

    :func:`apply_scenarios` keys its deltas by exact date, so only a date
    that *is* a forecast point does anything at all. Which dates those are
    depends on the data, not on the calendar: the forecast runs from the day
    after the last **transaction**, so on an account with something posted
    today it starts tomorrow, and on one quiet for a month it started weeks
    ago.

    The first point from today onward, then, and the first point at all when
    the whole forecast is already behind us. ``None`` when there is no
    forecast to put a scenario on.
    """
    if result is None or not result.forecast:
        return None
    day = today or datetime.date.today()
    return next((p.date for p in result.forecast if p.date >= day), result.forecast[0].date)


def point_shifted_by(result: ForecastResult, date: datetime.date) -> ForecastPoint | None:
    """The forecast point a scenario dated ``date`` actually moves, if any.

    :func:`apply_scenarios` keys its deltas by exact date
    (``deltas.get(p.date)``), so a scenario lands on the point sharing its
    date and on nothing else — not on the nearest one after it. A view
    marking a shift must use the same rule, or it pins a marker to a point
    that never moved.
    """
    return next((p for p in result.forecast if p.date == date), None)


def planned_delta(occurrence: PlannedOccurrence) -> Decimal:
    """How a planned occurrence moves the forecast: income up, anything else down."""
    if occurrence.type == TransactionType.INCOME:
        return occurrence.amount
    return -occurrence.amount


@dataclass(frozen=True, slots=True)
class ForecastKpis:
    """The four figures artboard 3a puts above the chart.

    Read off the same :class:`ForecastResult` the chart draws, and only that
    one: a preset or a scenario that moves the line moves these with it. The
    alternative — recomputing from the raw forecast — gives numbers that
    quietly disagree with the picture beside them.

    ``None`` where the result has nothing to read: a forecast with no
    history has no balance today, and one with no points has no horizon.
    """

    balance_today: float | None
    #: The day ``balance_today`` is from. Not necessarily today: history ends
    #: at the last transaction, so a quiet account's "balance today" is its
    #: balance as of whenever something last happened, and the figure should
    #: say so rather than let the label speak for it.
    balance_date: datetime.date | None
    predicted: float | None
    change: float | None
    #: Half the prediction interval at the horizon — the "± X" a reader can
    #: put either side of ``predicted``.
    confidence: float | None
    horizon_date: datetime.date | None


def forecast_kpis(result: ForecastResult) -> ForecastKpis:
    """Today, the horizon, the distance between them, and how sure we are.

    The horizon is the last forecast point rather than a fixed 30 days:
    asking for 90 and being told about day 30 is the chart and the figures
    answering different questions.
    """
    history = result.historical
    forecast = result.forecast
    balance_today = history[-1].value if history else None
    balance_date = history[-1].date if history else None
    if not forecast:
        return ForecastKpis(balance_today, balance_date, None, None, None, None)

    horizon = forecast[-1]
    change = None if balance_today is None else round(horizon.value - balance_today, 2)
    return ForecastKpis(
        balance_today=balance_today,
        balance_date=balance_date,
        predicted=horizon.value,
        change=change,
        confidence=round((horizon.upper - horizon.lower) / 2, 2),
        horizon_date=horizon.date,
    )


#: The horizons the Forecast page offers, in days, and the one it starts with.
FORECAST_HORIZONS: tuple[int, ...] = (30, 60, 90)
DEFAULT_FORECAST_HORIZON = 60

#: How many forecast days the page lists under the chart.
UPCOMING_DAYS = 14


@dataclass(frozen=True, slots=True)
class ScenarioPin:
    """A what-if and the forecast point it moved: ``None`` when its date is no point."""

    shift: ScenarioShift
    point: ForecastPoint | None


@dataclass(frozen=True, slots=True)
class ForecastView:
    """Everything the Forecast page draws, composed once on the server.

    ``result`` is the forecast with the preset, then the what-ifs, applied; the
    figures (``kpis``) are read off it, so they always agree with the line.
    ``baseline`` is the raw forecast with the same what-ifs, the dotted reference
    line, and only there when the preset is not the baseline.
    """

    result: ForecastResult
    baseline: ForecastResult | None
    kpis: ForecastKpis | None
    pins: list[ScenarioPin]
    #: The date a new what-if is offered: the first forecast point from today on.
    default_scenario_date: datetime.date

    @property
    def upcoming(self) -> list[ForecastPoint]:
        """The first forecast days, for the table under the chart."""
        return self.result.forecast[:UPCOMING_DAYS]


def compose_forecast(
    raw: ForecastResult,
    preset: ForecastPreset,
    shifts: list[ScenarioShift],
    today: datetime.date | None = None,
) -> ForecastView:
    """The preset first, then the what-ifs; the reference line gets the what-ifs only.

    Neither step asks the forecaster again: both shift the run in hand, so a
    what-if never costs a forecast (KAL-FCT-013).
    """
    day = today or datetime.date.today()
    if raw.insufficient_data or not raw.points:
        return ForecastView(raw, None, None, [], day)
    result = apply_scenarios(apply_preset(raw, preset), shifts)
    baseline = None if preset is ForecastPreset.BASELINE else apply_scenarios(raw, shifts)
    pins = [ScenarioPin(shift, point_shifted_by(result, shift.date)) for shift in shifts]
    return ForecastView(
        result=result,
        baseline=baseline,
        kpis=forecast_kpis(result),
        pins=pins,
        default_scenario_date=default_scenario_date(result, day) or day,
    )


def recent_points(
    points: list[ForecastPoint], days: int | None, today: datetime.date
) -> list[ForecastPoint]:
    """The forecast, and only the history of the last ``days`` days before today.

    What a chart draws, not what the model learned from: ``None`` keeps it all.
    """
    if days is None:
        return points
    first = today - datetime.timedelta(days=days)
    return [p for p in points if p.is_forecast or p.date >= first]


def _daily_net(
    rows: Sequence[Row[datetime.date, TransactionType, Decimal]],
) -> dict[datetime.date, float]:
    """Each day's net: income adds, an expense takes away, a transfer does nothing."""
    daily: dict[datetime.date, float] = {}
    for row in rows:
        d = (
            row.day
            if isinstance(row.day, datetime.date)
            else datetime.date.fromisoformat(str(row.day))
        )
        if row.type == TransactionType.INCOME:
            daily[d] = daily.get(d, 0.0) + float(row.total)
        elif row.type == TransactionType.EXPENSE:
            daily[d] = daily.get(d, 0.0) - float(row.total)
    return daily


class ForecastService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def available_accounts(self) -> list[Account]:
        result = await self.session.execute(select(Account))
        return by_name(result.scalars().all())

    async def forecast_account(
        self,
        account_id: int | None,
        horizon_days: int = 60,
        history_days: int = 365,
    ) -> ForecastResult:
        """Forecast daily balance for one account (or total if account_id is None)."""
        account_name = "All accounts"
        if account_id is not None:
            account = await self.session.get(Account, account_id)
            if account is None:
                raise NotFoundError(f"Account {account_id} not found")
            account_name = account.name

        # ── Pull daily net cashflow from DB ──────────────────────────────────
        # History ends today. A row dated after it (entered ahead, or the
        # rest of the month a seed fills) is not history: it would carry the
        # actual line past the chart's today and start the prediction late.
        # It moves the forecast instead, from its own day, as a planned one does.
        today = datetime.date.today()
        horizon_end = today + datetime.timedelta(days=horizon_days)
        since = today - datetime.timedelta(days=history_days)
        rows = await self._daily_totals(account_id, since, today)
        ahead = await self._daily_totals(
            account_id, today + datetime.timedelta(days=1), horizon_end
        )

        if not rows:
            return ForecastResult(
                account_name=account_name,
                points=[],
                insufficient_data=True,
                forecaster_model=active_forecaster_model(),
            )

        daily = _daily_net(rows)

        if len(daily) < 14:
            return ForecastResult(
                account_name=account_name,
                points=[],
                insufficient_data=True,
                forecaster_model=active_forecaster_model(),
            )

        # Today's balance as the starting point: a row dated ahead is not in it yet.
        balances = await AccountService(self.session).balances(
            [account_id] if account_id is not None else None, as_of=today
        )
        current_balance = float(sum(balances.values(), start=Decimal("0")))

        # Build cumulative balance series (working backwards from current balance)
        sorted_days = sorted(daily.keys())
        cumulative_from_start = 0.0
        running: dict[datetime.date, float] = {}
        for d in sorted_days:
            cumulative_from_start += daily[d]
            running[d] = cumulative_from_start

        # Shift so that last day = current_balance
        offset = current_balance - running[sorted_days[-1]]
        for d in sorted_days:
            running[d] += offset
        # A quiet day is still a day: the balance stood still until today, so
        # the actual line reaches the chart's today and the prediction starts
        # tomorrow, as the table under it does.
        if sorted_days[-1] < today:
            running[today] = current_balance
            sorted_days.append(today)

        # ── Run forecaster in thread pool (Prophet or naive fallback) ────────
        model = active_forecaster_model()
        tenant = current_tenant()
        cache_key = _ForecastCacheKey(
            account_id,
            horizon_days,
            history_days,
            model,
            schema=tenant.schema if tenant is not None else None,
            day=today,
        )
        forecaster_result = _forecast_cache.get(cache_key)
        if forecaster_result is None:
            forecaster = get_forecaster()
            forecaster_result = await asyncio.get_event_loop().run_in_executor(
                None,
                partial(forecaster.run, running, horizon_days),
            )
            if forecaster_result is not None:
                _forecast_cache[cache_key] = forecaster_result

        if forecaster_result is None:
            return ForecastResult(
                account_name=account_name,
                points=[],
                insufficient_data=True,
                forecaster_model=model,
                model_failed=True,
            )

        history_dates = set(sorted_days)
        points = [
            ForecastPoint(
                date=row_date,
                value=round(yhat, 2),
                lower=round(lower, 2),
                upper=round(upper, 2),
                is_forecast=row_date not in history_dates,
            )
            for row_date, yhat, lower, upper in forecaster_result
        ]

        # ── Overlay planned transactions on the forecast ──────────────────────
        from kaleta.services.planned_transaction_service import PlannedTransactionService

        planned_svc = PlannedTransactionService(self.session)
        planned_occs = await planned_svc.get_occurrences(
            today + datetime.timedelta(days=1), horizon_end, account_id
        )

        delta_by_date: dict[datetime.date, float] = {}
        for occ in planned_occs:
            delta = float(planned_delta(occ))
            delta_by_date[occ.date] = delta_by_date.get(occ.date, 0.0) + delta
        for day, delta in _daily_net(ahead).items():
            delta_by_date[day] = delta_by_date.get(day, 0.0) + delta

        if delta_by_date:
            cumulative = 0.0
            for point in points:
                if point.is_forecast:
                    cumulative += delta_by_date.get(point.date, 0.0)
                    point.value = round(point.value + cumulative, 2)
                    point.lower = round(point.lower + cumulative, 2)
                    point.upper = round(point.upper + cumulative, 2)

        return ForecastResult(
            account_name=account_name,
            points=points,
            planned_occurrences=planned_occs,
            forecaster_model=model,
        )

    async def _daily_totals(
        self, account_id: int | None, first: datetime.date, last: datetime.date
    ) -> Sequence[Row[datetime.date, TransactionType, Decimal]]:
        """Income and expense summed per day between two days (inclusive)."""
        stmt = (
            select(
                Transaction.date.label("day"),
                Transaction.type,
                func.sum(Transaction.amount).label("total"),
            )
            .where(
                Transaction.date >= first,
                Transaction.date <= last,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.id.not_in(loan_linked_transaction_ids()),
            )
            .group_by("day", Transaction.type)
            .order_by("day")
        )
        if account_id is not None:
            stmt = stmt.where(Transaction.account_id == account_id)
        return (await self.session.execute(stmt)).all()

    async def forecast_view(
        self,
        account_id: int | None,
        horizon_days: int,
        preset: ForecastPreset,
        shifts: list[ScenarioShift],
        today: datetime.date | None = None,
    ) -> ForecastView:
        """The Forecast page's answer: the forecast, composed (``compose_forecast``).

        Refused with ``ForecastUnavailableError`` when the model failed on a history
        long enough to forecast; too short a history is an answer, not a refusal.
        """
        raw = await self.forecast_account(account_id, horizon_days)
        if raw.model_failed:
            raise ForecastUnavailableError(
                "The forecast model gave no answer",
                message_key="forecast.unavailable",
            )
        return compose_forecast(raw, preset, shifts, today)
