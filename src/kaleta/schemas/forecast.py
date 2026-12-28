# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response schemas for ``/api/v1/forecast``."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.transaction import TransactionType
from kaleta.schemas.fields import CollapsedText, MoneyAmount

__all__ = [
    "MAX_FORECAST_SCENARIOS",
    "ForecastAccountOption",
    "ForecastHorizon",
    "ForecastKpisResponse",
    "ForecastPlannedResponse",
    "ForecastPointResponse",
    "ForecastPresetName",
    "ForecastResponse",
    "ForecastScenarioInput",
    "ForecastScenarioResponse",
    "ForecastSettings",
    "ForecastSettingsResponse",
    "ForecastViewRequest",
    "ForecastViewResponse",
]

#: The horizons the Forecast page offers, in days.
ForecastHorizon = Literal[30, 60, 90]
ForecastPresetName = Literal["conservative", "baseline", "optimistic"]

#: More what-ifs than a page shows; a bound, not a feature.
MAX_FORECAST_SCENARIOS = 50
MAX_SCENARIO_LABEL = 100

#: The chart's history window, in days: at least two weeks, at most the year learned from.
MIN_SHOWN_HISTORY_DAYS = 14
MAX_SHOWN_HISTORY_DAYS = 365
_AccountId = Annotated[int, Field(ge=1, le=2**31 - 1)]
#: Not blank, every run of space one space, as a label in a chip is read.
_Label = Annotated[CollapsedText, Field(max_length=MAX_SCENARIO_LABEL)]


class ForecastPointResponse(BaseModel):
    date: datetime.date
    value: Decimal
    lower: Decimal
    upper: Decimal
    #: False for the reconstructed history, true for the forecast after it.
    is_forecast: bool
    #: ``upper`` minus ``lower``: the height of the band a chart stacks on ``lower``.
    spread: Decimal


class ForecastKpisResponse(BaseModel):
    #: The balance on the last history day (``balance_date``), not necessarily today.
    balance_today: Decimal | None
    balance_date: datetime.date | None
    #: The forecast balance on the last forecast day (``horizon_date``).
    predicted: Decimal | None
    change: Decimal | None
    #: Half the prediction interval at the horizon.
    confidence: Decimal | None
    horizon_date: datetime.date | None


class ForecastResponse(BaseModel):
    account_id: int | None
    account_name: str
    horizon_days: int
    preset: str
    #: ``prophet`` or ``naive`` — which model produced the forecast.
    forecaster_model: str
    insufficient_data: bool
    points: list[ForecastPointResponse]
    kpis: ForecastKpisResponse | None


class ForecastScenarioInput(BaseModel):
    """A one-off amount laid over the forecast from its date on ("what-if").

    It moves the line only when its date is a forecast point; any other date is
    accepted and moves nothing, as the page always did.
    """

    model_config = ConfigDict(extra="forbid")

    label: _Label = Field(description="What the amount is, e.g. `Bonus`")
    date: datetime.date
    amount: MoneyAmount = Field(description="Below zero for money going out")


class ForecastSettings(BaseModel):
    """What the Forecast page shows: the account (null for all), horizon, preset, what-ifs."""

    # An answer always has every field, so a client need not test for one.
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    account_id: _AccountId | None = None
    horizon_days: ForecastHorizon = 60
    preset: ForecastPresetName = "baseline"
    scenarios: list[ForecastScenarioInput] = Field(
        default_factory=list, max_length=MAX_FORECAST_SCENARIOS
    )


class ForecastViewRequest(ForecastSettings):
    """The forecast to compute; the page's settings, and how much history to draw."""

    shown_history_days: int | None = Field(
        default=None,
        ge=MIN_SHOWN_HISTORY_DAYS,
        le=MAX_SHOWN_HISTORY_DAYS,
        description="Return only the history of the last this many days before today, "
        "for the chart; the model still learns from all of it. Null: all of it",
    )


class ForecastAccountOption(BaseModel):
    id: int
    name: str


class ForecastSettingsResponse(BaseModel):
    """The page's choices, and what this browser chose last."""

    accounts: list[ForecastAccountOption] = Field(description="The family's accounts, by name")
    horizons: list[int] = Field(description="The horizons on offer, in days")
    #: ``prophet`` or ``naive``: which model a forecast would run. Prophet is slow,
    #: and the only one whose presets differ, so the page shows them only then.
    forecaster_model: str
    settings: ForecastSettings


class ForecastPlannedResponse(BaseModel):
    """A planned transaction that falls inside the forecast period."""

    date: datetime.date
    name: str
    category_name: str | None
    type: TransactionType
    #: Signed as it moves the balance: above zero for income, below for expenses.
    signed_amount: Decimal


class ForecastScenarioResponse(BaseModel):
    label: str
    date: datetime.date
    amount: Decimal
    #: The forecast balance on the what-if's date, after it; null when the date is no
    #: forecast point, and the what-if then moved nothing.
    pin_value: Decimal | None


class ForecastViewResponse(BaseModel):
    """The Forecast page's answer: the line, its figures and its tables, composed."""

    account_id: int | None
    account_name: str
    horizon_days: int
    preset: str
    forecaster_model: str
    insufficient_data: bool
    #: Days of history the forecast was learned from.
    history_days: int
    points: list[ForecastPointResponse] = Field(
        description="History, then the forecast with the preset and the what-ifs applied"
    )
    baseline: list[ForecastPointResponse] = Field(
        description="The forecast without the preset but with the what-ifs; "
        "empty with the baseline preset"
    )
    upcoming: list[ForecastPointResponse] = Field(description="The first 14 forecast days")
    kpis: ForecastKpisResponse | None
    planned: list[ForecastPlannedResponse]
    scenarios: list[ForecastScenarioResponse]
    default_scenario_date: datetime.date = Field(
        description="The date a new what-if is offered: the first forecast day from today on"
    )
    today: datetime.date = Field(description="The server's today, where the chart marks it")
