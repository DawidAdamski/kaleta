# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Forecast page's answer, composed on the server (``compose_forecast``).

The order is the old page's: the preset first, then the what-ifs; the reference
line is the raw forecast with the same what-ifs. The figures come off the
composed line, so they move with it.
"""

from __future__ import annotations

import datetime
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ForecastUnavailableError
from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.transaction import TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import AccountService, CategoryService, TransactionService
from kaleta.services.forecast_service import (
    ForecastPoint,
    ForecastPreset,
    ForecastResult,
    ForecastService,
    ScenarioShift,
    clear_forecast_cache,
    compose_forecast,
)

DAY0 = datetime.date(2026, 3, 1)


def _point(day: int, value: float, lower: float, upper: float, *, forecast: bool) -> ForecastPoint:
    return ForecastPoint(DAY0 + datetime.timedelta(days=day), value, lower, upper, forecast)


def _raw() -> ForecastResult:
    """Two days of history, then five forecast days with a band of ±200."""
    history = [_point(d, 1000.0, 1000.0, 1000.0, forecast=False) for d in (0, 1)]
    forecast = [
        _point(d, 1000.0 + 100 * d, 800.0 + 100 * d, 1200.0 + 100 * d, forecast=True)
        for d in range(2, 7)
    ]
    return ForecastResult(account_name="PKO Main", points=[*history, *forecast])


def _shift(day: int, amount: float, label: str = "Premia") -> ScenarioShift:
    return ScenarioShift(label=label, date=DAY0 + datetime.timedelta(days=day), amount=amount)


TODAY = DAY0 + datetime.timedelta(days=3)


class TestCompose:
    def test_baseline_without_what_ifs_is_the_raw_forecast(self) -> None:
        view = compose_forecast(_raw(), ForecastPreset.BASELINE, [], TODAY)
        assert [p.value for p in view.result.forecast] == [1200, 1300, 1400, 1500, 1600]
        assert view.baseline is None
        assert view.kpis is not None
        assert (view.kpis.balance_today, view.kpis.predicted, view.kpis.change) == (
            1000.0,
            1600.0,
            600.0,
        )

    def test_a_what_if_moves_the_line_and_the_figures_from_its_day(self) -> None:
        view = compose_forecast(_raw(), ForecastPreset.BASELINE, [_shift(4, 5000.0)], TODAY)
        assert [p.value for p in view.result.forecast] == [1200, 1300, 6400, 6500, 6600]
        assert view.kpis is not None
        assert (view.kpis.predicted, view.kpis.change, view.kpis.confidence) == (
            6600.0,
            5600.0,
            200.0,
        )
        assert [pin.point.value if pin.point else None for pin in view.pins] == [6400.0]

    def test_a_what_if_on_a_day_without_a_point_moves_nothing(self) -> None:
        view = compose_forecast(_raw(), ForecastPreset.BASELINE, [_shift(30, 5000.0)], TODAY)
        assert view.result.forecast[-1].value == 1600.0
        assert [pin.point for pin in view.pins] == [None]

    def test_the_preset_comes_first_and_the_reference_keeps_the_what_ifs(self) -> None:
        view = compose_forecast(_raw(), ForecastPreset.CONSERVATIVE, [_shift(6, -100.0)], TODAY)
        # Halfway to the lower band (-100), then the what-if (-100) on the last day.
        assert [p.value for p in view.result.forecast] == [1100, 1200, 1300, 1400, 1400]
        assert view.baseline is not None
        assert [p.value for p in view.baseline.forecast] == [1200, 1300, 1400, 1500, 1500]

    def test_the_upcoming_days_are_the_first_forecast_points(self) -> None:
        view = compose_forecast(_raw(), ForecastPreset.BASELINE, [], TODAY)
        assert [p.date for p in view.upcoming] == [p.date for p in view.result.forecast]

    def test_a_new_what_if_is_offered_the_first_forecast_day_from_today(self) -> None:
        assert compose_forecast(
            _raw(), ForecastPreset.BASELINE, [], TODAY
        ).default_scenario_date == (TODAY)
        late = DAY0 + datetime.timedelta(days=40)
        view = compose_forecast(_raw(), ForecastPreset.BASELINE, [], late)
        assert view.default_scenario_date == DAY0 + datetime.timedelta(days=2)

    def test_insufficient_history_has_no_figures_and_offers_today(self) -> None:
        raw = ForecastResult(account_name="PKO Main", points=[], insufficient_data=True)
        view = compose_forecast(raw, ForecastPreset.OPTIMISTIC, [_shift(4, 10.0)], TODAY)
        assert (view.kpis, view.baseline, view.pins, view.default_scenario_date) == (
            None,
            None,
            [],
            TODAY,
        )


async def _account_with_history(session: AsyncSession, days: int) -> int:
    account = await AccountService(session).create(
        AccountCreate(name="PKO Main", type=AccountType.CHECKING)
    )
    category = await CategoryService(session).create(
        CategoryCreate(name="Spożywcze", type=CategoryType.EXPENSE)
    )
    today = datetime.date.today()
    for n in range(days):
        await TransactionService(session).create(
            TransactionCreate(
                account_id=account.id,
                category_id=category.id,
                amount="25.00",
                type=TransactionType.EXPENSE,
                date=today - datetime.timedelta(days=n),
            )
        )
    return account.id


class TestForecastView:
    @pytest.fixture(autouse=True)
    def _clean_cache(self) -> None:
        clear_forecast_cache()

    async def test_a_failed_model_is_refused_not_called_short_history(
        self, session: AsyncSession
    ) -> None:
        account = await _account_with_history(session, 20)
        broken = MagicMock(model_name="prophet")
        broken.run.return_value = None
        with (
            patch("kaleta.services.forecast_service.get_forecaster", return_value=broken),
            pytest.raises(ForecastUnavailableError) as refused,
        ):
            await ForecastService(session).forecast_view(account, 30, ForecastPreset.BASELINE, [])
        assert refused.value.message_key == "forecast.unavailable"

    async def test_short_history_is_an_answer(self, session: AsyncSession) -> None:
        account = await _account_with_history(session, 5)
        view = await ForecastService(session).forecast_view(
            account, 30, ForecastPreset.BASELINE, []
        )
        assert (view.result.insufficient_data, view.kpis) == (True, None)
