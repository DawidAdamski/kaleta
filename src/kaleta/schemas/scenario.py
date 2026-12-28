# SPDX-License-Identifier: AGPL-3.0-or-later
"""Schemas for the what-if scenario simulator."""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import CollapsedText, MoneyAmount
from kaleta.schemas.forecast import ForecastPointResponse, ForecastScenarioResponse
from kaleta.schemas.planned_transaction import RecurrenceFrequency

#: The horizon the panel offers, in months: the forecast presets, not a third scale.
DEFAULT_HORIZON_MONTHS = 12
MAX_HORIZON_MONTHS = 24
#: More changes than a page lists; a bound, not a feature.
MAX_SCENARIO_DELTAS = 50
MAX_DELTA_LABEL = 100
#: A raise of a hundred times the income is no scenario anyone plans.
MAX_INCOME_RISE = Decimal("10000")


class ScenarioDeltaKind(str, enum.Enum):  # noqa: UP042
    """The three things a reader can ask "what if" about."""

    #: Income rises or falls from a date onward, as a percentage or an amount.
    INCOME_CHANGE = "income_change"
    #: A single purchase or windfall on one date.
    ONE_OFF = "one_off"
    #: A new bill or a new income stream, repeating on a cadence.
    RECURRING = "recurring"


#: How many times a cadence fires in a month, for turning a repeating delta
#: into the monthly figure the runway is measured in. ``ONCE`` never repeats,
#: so it contributes nothing to a monthly rate.
_PER_MONTH: dict[RecurrenceFrequency, Decimal] = {
    RecurrenceFrequency.ONCE: Decimal("0"),
    RecurrenceFrequency.DAILY: Decimal("30"),
    RecurrenceFrequency.WEEKLY: Decimal("52") / Decimal("12"),
    RecurrenceFrequency.BIWEEKLY: Decimal("26") / Decimal("12"),
    RecurrenceFrequency.MONTHLY: Decimal("1"),
    RecurrenceFrequency.QUARTERLY: Decimal("1") / Decimal("3"),
    RecurrenceFrequency.YEARLY: Decimal("1") / Decimal("12"),
}


#: Losing all of your income. Allowed, and the case the emergency-fund
#: runway exists for; what cannot happen is losing more than all of it.
FULL_INCOME_CUT = Decimal("-100")


def occurrences_per_month(cadence: RecurrenceFrequency) -> Decimal:
    """How often *cadence* fires in an average month."""
    return _PER_MONTH[cadence]


class ScenarioDelta(BaseModel):
    """One change laid over the baseline forecast.

    ``amount`` is signed the way the ledger is: negative takes money out
    (a purchase, a new bill), positive puts it in (a windfall, a raise).
    An income change may instead carry ``percent``, which is read against
    the income the account actually earned — the balance series alone
    cannot say what a third of someone's income is.
    """

    kind: ScenarioDeltaKind
    #: Not blank; the page names an unnamed change after its kind.
    label: Annotated[CollapsedText, Field(max_length=MAX_DELTA_LABEL)]
    start_date: datetime.date
    amount: MoneyAmount | None = None
    percent: Decimal | None = None
    cadence: RecurrenceFrequency | None = None

    @field_validator("percent")
    @classmethod
    def _check_percent(cls, value: Decimal | None) -> Decimal | None:
        """At the field, in the member's language: the one rule a reader breaks by typing."""
        if value is not None and value < FULL_INCOME_CUT:
            raise PydanticCustomError(
                "income_cut",
                "Income cannot fall by more than 100%",
                {"message_key": "scenarios.bad_percent"},
            )
        if value is not None and value > MAX_INCOME_RISE:
            raise PydanticCustomError(
                "income_rise",
                "Income cannot rise by more than 10000%",
                {"message_key": "scenarios.bad_percent_rise"},
            )
        return value

    @model_validator(mode="after")
    def _check_shape(self) -> ScenarioDelta:
        """Reject a delta that carries a field its kind cannot use.

        Silently ignoring an extra ``percent`` or ``cadence`` would let a
        caller believe a scenario it never built: "40,000 off, −30%" would
        apply only the 40,000, and say nothing about the rest.
        """
        if self.kind is ScenarioDeltaKind.INCOME_CHANGE:
            if (self.amount is None) == (self.percent is None):
                _bad_change("An income change needs exactly one of amount or percent")
        else:
            if self.amount is None:
                _bad_change(f"A {self.kind.value} delta needs an amount")
            if self.percent is not None:
                _bad_change(f"A {self.kind.value} delta is an amount, not a percentage")
        if self.kind is ScenarioDeltaKind.RECURRING:
            if self.cadence is None:
                _bad_change("A recurring delta needs a cadence")
        elif self.cadence is not None:
            _bad_change(f"A {self.kind.value} delta does not repeat, so it has no cadence")
        return self


def _bad_change(message: str) -> None:
    """A shape the panel's form cannot send; another client gets the sentence too."""
    raise PydanticCustomError("bad_change", message, {"message_key": "scenarios.bad_change"})


class ScenarioVerdict(BaseModel):
    """The sentence above the chart: what the deltas did, in figures.

    Every ``…_before`` reads the untouched baseline, so a reader can see
    the size of the change rather than only where it landed.
    """

    #: Net change to monthly cashflow, positive when the scenario leaves
    #: more money each month.
    monthly_delta: Decimal
    balance_before: Decimal | None
    balance_after: Decimal | None
    #: First day the projected balance goes below zero, baseline and after.
    #: ``None`` when it never does — which is the answer worth having.
    first_negative_before: datetime.date | None
    first_negative_after: datetime.date | None
    #: Months of essential spending the emergency funds cover. ``None``
    #: when nothing is set aside or nothing has been spent to measure.
    runway_before: Decimal | None
    runway_after: Decimal | None

    @property
    def goes_negative(self) -> bool:
        """The scenario runs the balance out when the baseline did not."""
        return self.first_negative_after is not None and self.first_negative_before is None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def outcome(self) -> Literal["goes_negative", "still_negative", "stays_positive"]:
        """Which of the three sentences the verdict says."""
        if self.goes_negative:
            return "goes_negative"
        if self.first_negative_after is not None:
            return "still_negative"
        return "stays_positive"


_AccountId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class ScenarioSimulationRequest(BaseModel):
    """An account (null for all), a horizon in months, and the changes to lay over it."""

    model_config = ConfigDict(extra="forbid")

    account_id: _AccountId | None = None
    horizon_months: int = Field(default=DEFAULT_HORIZON_MONTHS, ge=1, le=MAX_HORIZON_MONTHS)
    deltas: list[ScenarioDelta] = Field(default_factory=list, max_length=MAX_SCENARIO_DELTAS)


class ScenarioSimulationResponse(BaseModel):
    """The baseline forecast, the same with the changes on it, and the verdict."""

    account_id: int | None
    account_name: str
    horizon_months: int
    forecaster_model: str
    insufficient_data: bool
    points: list[ForecastPointResponse] = Field(
        description="History, then the forecast with the changes applied"
    )
    baseline: list[ForecastPointResponse] = Field(
        description="The forecast without the changes; empty when there are none"
    )
    scenarios: list[ForecastScenarioResponse] = Field(
        description="The first event of each change, at most six, as the chart pins them; "
        "`pin_value` is the balance after it"
    )
    verdict: ScenarioVerdict | None = Field(description="Null when the history is too short")
    today: datetime.date = Field(description="The server's today, where the chart marks it")


__all__ = [
    "DEFAULT_HORIZON_MONTHS",
    "FULL_INCOME_CUT",
    "MAX_HORIZON_MONTHS",
    "MAX_SCENARIO_DELTAS",
    "ScenarioDelta",
    "ScenarioDeltaKind",
    "ScenarioSimulationRequest",
    "ScenarioSimulationResponse",
    "ScenarioVerdict",
    "occurrences_per_month",
]
