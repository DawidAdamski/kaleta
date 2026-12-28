# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kaleta.core.reservoir import ReservoirState
from kaleta.models.reserve_fund import ReserveFundBackingMode, ReserveFundKind

__all__ = [
    "FundProgressStatus",
    "GoalClose",
    "GoalContribution",
    "GoalState",
    "ReserveFundBackingMode",
    "ReserveFundBoard",
    "ReserveFundCard",
    "ReserveFundCreate",
    "ReserveFundKind",
    "ReserveFundResponse",
    "ReserveFundUpdate",
    "ReserveFundWithProgress",
    "ReservoirLevelResponse",
    "SpendingTarget",
]

_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class ReserveFundBase(BaseModel):
    """Shared editable fields for a reserve fund."""

    name: str = Field(..., min_length=1, max_length=100)
    kind: ReserveFundKind
    target_amount: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)
    backing_mode: ReserveFundBackingMode = ReserveFundBackingMode.ACCOUNT
    backing_account_id: int | None = None
    backing_category_id: int | None = None
    emergency_multiplier: int | None = Field(default=None, ge=1, le=24)
    #: Target = multiplier × 12-month average monthly spend instead of
    #: ``target_amount``. Needs a multiplier to multiply by.
    target_from_spending: bool = False
    #: When a savings goal should be full. Only a goal (kind ``vacation``)
    #: has one; it drives the monthly pace on its card.
    target_date: datetime.date | None = None

    @model_validator(mode="after")
    def _check_backing_ref(self) -> ReserveFundBase:
        if self.backing_mode == ReserveFundBackingMode.ACCOUNT:
            if self.backing_account_id is None:
                raise ValueError("backing_account_id is required when backing_mode=account")
            if self.backing_category_id is not None:
                raise ValueError("backing_category_id must be null when backing_mode=account")
        else:
            if self.backing_category_id is None:
                raise ValueError("backing_category_id is required when backing_mode=envelope")
            if self.backing_account_id is not None:
                raise ValueError("backing_account_id must be null when backing_mode=envelope")
        if self.target_from_spending and self.emergency_multiplier is None:
            raise ValueError("emergency_multiplier is required when target_from_spending is set")
        if self.target_date is not None and self.kind != ReserveFundKind.VACATION:
            raise ValueError("Only a savings goal (kind=vacation) has a target_date")
        return self


class ReserveFundCreate(ReserveFundBase):
    pass


class ReserveFundUpdate(BaseModel):
    """All fields optional — PATCH semantics."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    kind: ReserveFundKind | None = None
    target_amount: Decimal | None = Field(default=None, ge=Decimal("0"), decimal_places=2)
    backing_mode: ReserveFundBackingMode | None = None
    backing_account_id: int | None = None
    backing_category_id: int | None = None
    emergency_multiplier: int | None = Field(default=None, ge=1, le=24)
    target_from_spending: bool | None = None
    target_date: datetime.date | None = None


class ReserveFundResponse(ReserveFundBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_archived: bool = False
    archived_at: datetime.datetime | None = None


class ReserveFundWithProgress(ReserveFundResponse):
    """A fund plus derived progress metrics for the dashboard/wizard card."""

    current_balance: Decimal
    progress_pct: Decimal = Field(..., description="0.00–1.00+, clamp in UI if desired.")
    months_of_coverage: Decimal | None = None
    #: Goals with a target date only: whole months left, and what must go in
    #: each of them to reach the target (zero once it is reached).
    months_left: int | None = None
    monthly_pace: Decimal | None = None


class GoalContribution(BaseModel):
    """Money moved into a goal's backing account from another account."""

    amount: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    from_account_id: _RowId
    #: ``None``: today, on the server.
    date: datetime.date | None = None
    description: str = Field(default="", max_length=500)


class GoalClose(BaseModel):
    """Close a goal: archive it and, optionally, move its balance out."""

    release_to_account_id: _RowId | None = None
    #: ``None``: today, on the server.
    date: datetime.date | None = None
    description: str = Field(default="", max_length=500)


# ── The funds page (``/wizard/safety-funds``) ────────────────────────────────


class FundProgressStatus(enum.StrEnum):
    """The colour band of a fund's progress: at target, half way, or below."""

    GOOD = "good"
    WARNING = "warning"
    BAD = "bad"


class GoalState(enum.StrEnum):
    """What a goal with a target date still asks for (``KAL-GOL-003``)."""

    REACHED = "reached"
    DUE_NOW = "due_now"
    PACE = "pace"


class ReservoirLevelResponse(BaseModel):
    """The fund drawn as a reservoir (``KAL-RSV``): ``kaleta.core.reservoir``."""

    state: ReservoirState
    percent: int
    #: The drawn height of the water, 0…1.
    fill: Decimal
    #: The basin's width as a share of the widest one on the page, 0.35…1.
    width: Decimal


class ReserveFundCard(ReserveFundWithProgress):
    """One fund as the funds page shows it: its progress, read for the card."""

    backing_account_name: str | None = None
    #: The backing account's currency; ``None`` without a live account.
    currency: str | None = None
    #: ``progress_pct`` as the whole percent the card prints.
    percent: int
    status: FundProgressStatus
    #: An emergency fund with a multiplier and a target: the balance in months of
    #: ``target / multiplier``, to 0.1. ``None`` otherwise (the card then shows
    #: ``months_of_coverage``).
    survival_months: Decimal | None = None
    #: Where the bar's month ticks stand, in percent: an emergency fund of 2 or
    #: more months has one between every two months.
    month_ticks: list[int] = []
    #: A goal with a target date: what its pace line says.
    goal_state: GoalState | None = None
    #: A goal: the account its balance goes back to when it closes — the source
    #: of its latest contribution while that is another account; ``None``
    #: keeps the money where it is.
    release_account_id: int | None = None
    reservoir: ReservoirLevelResponse


class SpendingTarget(BaseModel):
    """A target derived from spending for one multiplier (``KAL-FND-002``)."""

    months: int
    target: Decimal


class ReserveFundBoard(BaseModel):
    """Everything the funds page shows, in one answer."""

    #: Not archived, in the page's order.
    funds: list[ReserveFundCard]
    archived: list[ReserveFundCard]
    #: The 12-month average monthly spend a derived target multiplies.
    monthly_spending: Decimal
    #: The derived target for every multiplier the form offers (1…24).
    spending_targets: list[SpendingTarget]
