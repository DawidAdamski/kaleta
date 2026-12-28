# SPDX-License-Identifier: AGPL-3.0-or-later
"""Schemas for the unplanned-expenses radar (irregular recurring costs)."""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.core.irregular import monthly_contribution
from kaleta.schemas.fields import CollapsedText, MoneyAmount
from kaleta.schemas.planned_transaction import RecurrenceFrequency

_CENTS = Decimal("0.01")

__all__ = [
    "RadarCandidate",
    "RadarCandidateAction",
    "RadarCandidatePlan",
    "RadarCandidateResponse",
    "RadarPanel",
    "RadarPlanned",
    "RadarPlannedRow",
    "RadarSummary",
]


class RadarCandidate(BaseModel):
    """An irregular cost that repeated often enough to look like a pattern.

    Unlike a subscription candidate this is low-frequency: consecutive
    occurrences sit at least two months apart, and the amount is allowed to
    drift (car service, dentist, school fees).
    """

    payee_id: int | None
    source_name: str
    typical_amount: Decimal
    occurrences: int
    first_seen_at: datetime.date
    last_seen_at: datetime.date
    average_gap_days: int
    next_expected_at: datetime.date
    frequency: RecurrenceFrequency
    interval: int
    yearly_estimate: Decimal
    account_id: int
    category_id: int | None
    occurrence_dates: list[datetime.date]
    transaction_ids: list[int]


class RadarSummary(BaseModel):
    """Roll-up of every candidate — the irregular-fund suggestion line."""

    candidate_count: int
    yearly_total: Decimal
    monthly_equivalent: Decimal

    @classmethod
    def from_candidates(cls, candidates: list[RadarCandidate]) -> RadarSummary:
        """Total what the radar found, as a year and as a month of saving."""
        yearly = sum((c.yearly_estimate for c in candidates), Decimal("0"))
        yearly = yearly.quantize(_CENTS, rounding=ROUND_HALF_UP)
        return cls(
            candidate_count=len(candidates),
            yearly_total=yearly,
            # The irregular fund's own rule, so the suggestion and the fund agree.
            monthly_equivalent=monthly_contribution(yearly),
        )


class RadarPlannedRow(BaseModel):
    """A planned transaction that carries charges predating its start date.

    Conversion from the radar is what normally produces those links, but
    nothing records who made them — a charge linked by hand appears here too.
    """

    planned_id: int
    name: str
    amount: Decimal
    frequency: RecurrenceFrequency
    interval: int
    start_date: datetime.date
    linked_count: int
    linked_dates: list[datetime.date]


# ── What the radar page reads and sends ───────────────────────────────────────

#: An id the database can hold.
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]
_Key = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class RadarCandidateResponse(BaseModel):
    """A candidate as the page shows it, named by a key instead of its charges."""

    key: str = Field(description="Names the candidate in plan and dismiss")
    payee_id: int | None
    name: str = Field(description="The payee's name, or the merchant of the descriptions")
    typical_amount: Decimal
    occurrences: int
    last_seen_at: datetime.date
    occurrence_dates: list[datetime.date]
    next_expected_at: datetime.date
    frequency: RecurrenceFrequency
    interval: int
    yearly_estimate: Decimal
    account_id: int | None = Field(description="The account of the last charge")
    category_id: int | None = Field(
        description="The category most charges were filed under, if it is an expense one"
    )


class RadarPanel(BaseModel):
    """Everything the radar page shows."""

    summary: RadarSummary
    candidates: list[RadarCandidateResponse]
    planned: list[RadarPlannedRow] = Field(
        description="Plans carrying charges dated before them, linked by the radar or otherwise"
    )


class RadarCandidateAction(BaseModel):
    """A candidate, named by its key, detected again on the server."""

    model_config = ConfigDict(extra="forbid")

    key: _Key


def _chosen(value: int | None) -> int:
    if value is None:
        raise PydanticCustomError(
            "choose", "A plan needs an account", {"message_key": "errors.field.choose"}
        )
    return value


def _sent[T](value: T | None) -> T:
    """A field may be left out, but not sent empty."""
    if value is None:
        raise PydanticCustomError(
            "missing", "This field cannot be null", {"message_key": "errors.field.required"}
        )
    return value


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "The amount must be above 0",
            {"message_key": "errors.field.above", "gt": 0},
        )
    return value


class RadarCandidatePlan(RadarCandidateAction):
    """The plan made from a candidate. A field left out takes the candidate's value.

    ``category_id: null`` is a plan without a category; ``account_id`` cannot be null.
    """

    name: Annotated[
        Annotated[CollapsedText, StringConstraints(max_length=100)] | None,
        AfterValidator(_sent),
    ] = None
    amount: Annotated[
        Annotated[MoneyAmount, AfterValidator(_positive)] | None, AfterValidator(_sent)
    ] = None
    start_date: Annotated[datetime.date | None, AfterValidator(_sent)] = None
    account_id: Annotated[_RowId | None, AfterValidator(_chosen)] = None
    category_id: _RowId | None = None


class RadarPlanned(BaseModel):
    """The planned transaction made from a candidate."""

    planned_transaction_id: int
    name: str
