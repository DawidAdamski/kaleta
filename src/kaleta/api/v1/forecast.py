# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/forecast`` — where an account's balance is heading."""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_current_user_id, get_session
from kaleta.auth.forecast_preferences import ForecastPreferenceStore
from kaleta.exceptions import ValidationError
from kaleta.schemas.forecast import (
    MAX_FORECAST_SCENARIOS,
    ForecastAccountOption,
    ForecastKpisResponse,
    ForecastPlannedResponse,
    ForecastPointResponse,
    ForecastResponse,
    ForecastScenarioInput,
    ForecastScenarioResponse,
    ForecastSettings,
    ForecastSettingsResponse,
    ForecastViewRequest,
    ForecastViewResponse,
)
from kaleta.schemas.scenario import ScenarioSimulationRequest, ScenarioSimulationResponse
from kaleta.services.forecast_service import (
    FORECAST_HORIZONS,
    ForecastKpis,
    ForecastPoint,
    ForecastPreset,
    ForecastService,
    ScenarioShift,
    apply_preset,
    forecast_kpis,
    planned_delta,
    point_shifted_by,
    recent_points,
)
from kaleta.services.forecasters import active_forecaster_model
from kaleta.services.ledger_preferences import NewTransactionDefaultsService
from kaleta.services.scenario_service import ScenarioService

#: How many changes get a pin on the chart of the what-if panel: past half a
#: dozen the chart is more label than line, and the list beside it names them all.
MAX_SIMULATION_PINS = 6

#: The longest horizon one request may ask for — the scenario wizard's 24 × 30 days.
MAX_FORECAST_HORIZON_DAYS = 720

router = APIRouter(prefix="/forecast", tags=["Forecast"])


def _money(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _money_or_none(value: float | None) -> Decimal | None:
    return None if value is None else _money(value)


@router.get(
    "/balance",
    response_model=ForecastResponse,
    summary="Forecast an account's balance",
    description=(
        "The daily balance history of one account (all accounts without `account_id`), "
        "then `horizon_days` forecast points with a lower and upper band, starting the "
        "day after the last transaction. `preset` leans the line toward the lower "
        "(conservative) or upper (optimistic) band. With fewer than 14 days of history "
        "the response has `insufficient_data` true, no points and no kpis. "
        "`forecaster_model` says whether Prophet or the naive fallback ran."
    ),
    responses={404: {"description": "The account does not exist"}},
)
async def forecast_balance(
    account_id: int | None = Query(None, description="Omit for all accounts together"),
    horizon_days: int = Query(60, ge=1, le=MAX_FORECAST_HORIZON_DAYS),
    preset: ForecastPreset = Query(ForecastPreset.BASELINE),
    session: AsyncSession = Depends(get_session),
) -> ForecastResponse:
    raw = await ForecastService(session).forecast_account(account_id, horizon_days)
    result = apply_preset(raw, preset)
    kpis = None if result.insufficient_data else _kpis(forecast_kpis(result))
    return ForecastResponse(
        account_id=account_id,
        account_name=result.account_name,
        horizon_days=horizon_days,
        preset=preset.value,
        forecaster_model=result.forecaster_model,
        insufficient_data=result.insufficient_data,
        points=[_point(p) for p in result.points],
        kpis=kpis,
    )


def _point(point: ForecastPoint) -> ForecastPointResponse:
    return ForecastPointResponse(
        date=point.date,
        value=_money(point.value),
        lower=_money(point.lower),
        upper=_money(point.upper),
        is_forecast=point.is_forecast,
        spread=_money(point.upper) - _money(point.lower),
    )


def _kpis(kpis: ForecastKpis) -> ForecastKpisResponse:
    return ForecastKpisResponse(
        balance_today=_money_or_none(kpis.balance_today),
        balance_date=kpis.balance_date,
        predicted=_money_or_none(kpis.predicted),
        change=_money_or_none(kpis.change),
        confidence=_money_or_none(kpis.confidence),
        horizon_date=kpis.horizon_date,
    )


@router.post(
    "/view",
    response_model=ForecastViewResponse,
    summary="Forecast for the Forecast page, with a preset and what-ifs",
    description=(
        "Computes, stores nothing. The forecast of `GET /forecast/balance` with the "
        "preset applied first, then every what-if from its date on; the figures, the "
        "first 14 forecast days and the reference line (`baseline`, only with a preset "
        "other than `baseline`) are read off that result. A what-if moves the line only "
        "when its date is a forecast day (`pin_value` is null otherwise). `planned` lists "
        "the planned transactions inside the prediction. With fewer than 14 days of "
        "history `insufficient_data` is true. When the model fails on a history long "
        "enough to forecast, the answer is 503 `forecast_unavailable`."
    ),
    responses={
        404: {"description": "The account does not exist"},
        503: {"description": "The forecast model gave no answer"},
    },
)
async def forecast_view(
    data: ForecastViewRequest,
    session: AsyncSession = Depends(get_session),
) -> ForecastViewResponse:
    if data.account_id is not None:
        await NewTransactionDefaultsService(session).require_account(
            data.account_id, field="account_id"
        )
    shifts = [
        ScenarioShift(label=s.label, date=s.date, amount=float(s.amount)) for s in data.scenarios
    ]
    today = datetime.date.today()
    view = await ForecastService(session).forecast_view(
        data.account_id, data.horizon_days, ForecastPreset(data.preset), shifts, today
    )
    result = view.result
    return ForecastViewResponse(
        account_id=data.account_id,
        account_name=result.account_name,
        horizon_days=data.horizon_days,
        preset=data.preset,
        forecaster_model=result.forecaster_model,
        insufficient_data=result.insufficient_data,
        history_days=len(result.historical),
        points=[_point(p) for p in recent_points(result.points, data.shown_history_days, today)],
        baseline=[_point(p) for p in view.baseline.forecast] if view.baseline else [],
        upcoming=[_point(p) for p in view.upcoming],
        kpis=None if view.kpis is None else _kpis(view.kpis),
        planned=[
            ForecastPlannedResponse(
                date=occ.date,
                name=occ.name,
                category_name=occ.category_name,
                type=occ.type,
                signed_amount=planned_delta(occ),
            )
            for occ in result.planned_occurrences
        ],
        scenarios=[
            ForecastScenarioResponse(
                label=pin.shift.label,
                date=pin.shift.date,
                amount=scenario.amount,
                pin_value=None if pin.point is None else _money(pin.point.value),
            )
            for pin, scenario in zip(view.pins, data.scenarios, strict=False)
        ],
        default_scenario_date=view.default_scenario_date,
        today=today,
    )


@router.get(
    "/settings",
    response_model=ForecastSettingsResponse,
    summary="The Forecast page's choices and what this browser chose",
    description=(
        "The accounts and horizons on offer, the model a forecast runs with, and the "
        "account, horizon, preset and what-ifs this browser chose last. A stored value "
        "that is no longer on offer reads as the default; a stored what-if that cannot "
        "be read is left out. For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def forecast_settings(
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> ForecastSettingsResponse:
    accounts = await ForecastService(session).available_accounts()
    stored = ForecastPreferenceStore.read()
    if stored.account_id not in {account.id for account in accounts}:
        stored = stored.model_copy(update={"account_id": None})
    return ForecastSettingsResponse(
        accounts=[ForecastAccountOption(id=a.id, name=a.name) for a in accounts],
        horizons=list(FORECAST_HORIZONS),
        forecaster_model=active_forecaster_model(),
        settings=stored,
    )


@router.put(
    "/settings",
    status_code=204,
    summary="Remember what the Forecast page shows in this browser",
    description=(
        "The account (null for all), horizon, preset and what-ifs, kept with this "
        "browser's session. An account the family does not have answers 404. "
        "For cookie sessions only: a bearer token is refused with 401."
    ),
    responses={404: {"description": "The account does not exist"}},
)
async def save_forecast_settings(
    data: ForecastSettings,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    if data.account_id is not None:
        await NewTransactionDefaultsService(session).require_account(
            data.account_id, field="account_id"
        )
    ForecastPreferenceStore.save(data)


@router.post(
    "/scenarios",
    status_code=201,
    response_model=ForecastSettings,
    summary="Add a what-if to the Forecast page of this browser",
    description=(
        "Appends one what-if to those this browser keeps and answers with all its "
        f"settings. At most {MAX_FORECAST_SCENARIOS} what-ifs: one more answers 422. "
        "For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def add_forecast_scenario(
    data: ForecastScenarioInput,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    _session: AsyncSession = Depends(get_session),
) -> ForecastSettings:
    stored = ForecastPreferenceStore.read()
    if len(stored.scenarios) >= MAX_FORECAST_SCENARIOS:
        raise ValidationError(
            f"At most {MAX_FORECAST_SCENARIOS} what-ifs",
            message_key="forecast.scenarios_full",
            params={"count": MAX_FORECAST_SCENARIOS},
            field="label",
        )
    updated = stored.model_copy(update={"scenarios": [*stored.scenarios, data]})
    ForecastPreferenceStore.save(updated)
    return updated


@router.post(
    "/simulation",
    response_model=ScenarioSimulationResponse,
    summary="What-if scenarios: changes laid over an account's forecast",
    description=(
        "Computes, stores nothing. The forecast of `account_id` (all accounts when "
        "null) over `horizon_months` (30 days each), then every change in `deltas`: "
        "an income change (an amount, or a percent of the income the account earned "
        "in the last three months), a one-off amount, or a recurring amount. A change "
        "dated before the first forecast day starts on it. `points` is the history "
        "and the changed forecast, `baseline` the forecast without the changes, "
        "`verdict` the figures before and after. With fewer than 14 days of history "
        "`insufficient_data` is true and `verdict` null. When the model fails on a "
        "history long enough to forecast, the answer is 503 `forecast_unavailable`."
    ),
    responses={
        404: {"description": "The account does not exist"},
        503: {"description": "The forecast model gave no answer"},
    },
)
async def simulate_scenarios(
    data: ScenarioSimulationRequest,
    session: AsyncSession = Depends(get_session),
) -> ScenarioSimulationResponse:
    if data.account_id is not None:
        await NewTransactionDefaultsService(session).require_account(
            data.account_id, field="account_id"
        )
    simulation = await ScenarioService(session).simulate_account(
        data.account_id, data.horizon_months, data.deltas
    )
    baseline, projected = simulation.baseline, simulation.projected
    return ScenarioSimulationResponse(
        account_id=data.account_id,
        account_name=projected.account_name,
        horizon_months=data.horizon_months,
        forecaster_model=projected.forecaster_model,
        insufficient_data=projected.insufficient_data,
        points=[_point(p) for p in projected.points],
        # Without changes the two lines are one, and a dotted twin reads as noise.
        baseline=[_point(p) for p in baseline.forecast] if data.deltas else [],
        scenarios=[
            ForecastScenarioResponse(
                label=pin.label,
                date=pin.date,
                amount=_money(pin.amount),
                pin_value=_money_or_none(
                    None
                    if (point := point_shifted_by(projected, pin.date)) is None
                    else point.value
                ),
            )
            for pin in simulation.pins[:MAX_SIMULATION_PINS]
        ],
        verdict=None if projected.insufficient_data else simulation.verdict,
        today=datetime.date.today(),
    )
