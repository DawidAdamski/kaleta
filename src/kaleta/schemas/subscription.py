# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)
from pydantic_core import PydanticCustomError

from kaleta.core.cadence import CadenceKind
from kaleta.models.subscription import SubscriptionStatus
from kaleta.schemas.fields import MoneyAmount, OptionalText

#: The bounds of ``cadence_days``, and the cadence a form left empty gets.
CADENCE_MIN_DAYS = 1
CADENCE_MAX_DAYS = 400
DEFAULT_CADENCE_DAYS = 30
#: The longest detector window a request may ask for: five years.
MAX_WINDOW_DAYS = 1825


def _whole_days(value: object) -> object:
    """A whole number of days from what a form holds: ``365``, ``"365"``, ``365.0``.

    Empty is the default of 30; anything else is refused with the message the
    member reads.
    """
    if value is None or value == "":
        return None
    whole = PydanticCustomError(
        "cadence_whole_days",
        "Cadence must be a whole number of days.",
        {"message_key": "errors.subscription.cadence_whole_days"},
    )
    if isinstance(value, bool):
        raise whole
    if isinstance(value, int):
        days = value
    else:
        try:
            number = Decimal(str(value).strip().replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise whole from exc
        if not number.is_finite() or number != number.to_integral_value():
            raise whole
        days = int(number)
    if not CADENCE_MIN_DAYS <= days <= CADENCE_MAX_DAYS:
        raise PydanticCustomError(
            "cadence_range",
            "Cadence must be between {min} and {max} days.",
            {
                "message_key": "errors.subscription.cadence_range",
                "min": CADENCE_MIN_DAYS,
                "max": CADENCE_MAX_DAYS,
            },
        )
    return days


def _whole_days_or_default(value: object) -> object:
    days = _whole_days(value)
    return DEFAULT_CADENCE_DAYS if days is None else days


def _positive(value: Decimal | None) -> Decimal | None:
    """Above zero once rounded to the grosz."""
    if value is not None and value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "The amount must be above 0",
            {"message_key": "errors.field.above", "gt": 0},
        )
    return value


def _named(value: str | None) -> str | None:
    if value is not None and not value:
        raise PydanticCustomError(
            "string_too_short",
            "A subscription needs a name",
            {"message_key": "errors.subscription.name_required"},
        )
    return value


#: An id the database can hold.
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]
_Name = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200), AfterValidator(_named)
]
_Amount = Annotated[MoneyAmount, AfterValidator(_positive)]
_Cadence = Annotated[int | None, BeforeValidator(_whole_days)]
_Window = Annotated[int, Field(ge=1, le=MAX_WINDOW_DAYS)]


class SubscriptionBase(BaseModel):
    """Shared editable fields for a subscription."""

    name: str = Field(..., min_length=1, max_length=200)
    amount: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    cadence_days: int = Field(default=30, ge=1, le=400)
    payee_id: int | None = None
    category_id: int | None = None
    first_seen_at: datetime.date | None = None
    next_expected_at: datetime.date | None = None
    url: str | None = Field(default=None, max_length=500)
    auto_renew: bool = True
    notes: str | None = Field(default=None, max_length=4000)


class SubscriptionCreate(BaseModel):
    """A new subscription. Text is trimmed; an empty URL or note is none."""

    name: _Name
    amount: _Amount
    cadence_days: Annotated[int, BeforeValidator(_whole_days_or_default)] = DEFAULT_CADENCE_DAYS
    payee_id: _RowId | None = None
    category_id: _RowId | None = None
    first_seen_at: datetime.date | None = None
    next_expected_at: datetime.date | None = None
    url: OptionalText = Field(default=None, max_length=500)
    auto_renew: bool = True
    notes: OptionalText = Field(default=None, max_length=4000)


class SubscriptionUpdate(BaseModel):
    """PATCH semantics — only the fields sent change; a null clears one."""

    name: _Name | None = None
    amount: _Amount | None = None
    cadence_days: _Cadence = None
    payee_id: _RowId | None = None
    category_id: _RowId | None = None
    first_seen_at: datetime.date | None = None
    next_expected_at: datetime.date | None = None
    url: OptionalText = Field(default=None, max_length=500)
    auto_renew: bool | None = None
    notes: OptionalText = Field(default=None, max_length=4000)
    status: SubscriptionStatus | None = None
    muted_until: datetime.date | None = None
    cancelled_at: datetime.date | None = None


class SubscriptionResponse(SubscriptionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: SubscriptionStatus
    muted_until: datetime.date | None = None
    cancelled_at: datetime.date | None = None
    last_seen_at: datetime.date | None = None


class DetectorCandidate(BaseModel):
    """A recurring-charge group surfaced by the detector."""

    payee_id: int | None
    payee_name: str
    amount: Decimal
    cadence_days: int
    occurrences: int
    first_seen_at: datetime.date
    last_seen_at: datetime.date
    next_expected_at: datetime.date
    # What "Create planned transaction" needs (KAL-REC-002): where the charge
    # was paid from, what it was filed under, and the charges themselves so
    # the new plan can carry them as history.
    account_id: int | None = None
    category_id: int | None = None
    transaction_ids: list[int] = Field(default_factory=list)
    #: Which group of charges this is, the same at the next detection: the
    #: payee's id, or the blind index of the merchant key, and the amount bucket.
    key: str = ""


class RenewalRow(BaseModel):
    """A single upcoming-charge row."""

    subscription_id: int
    name: str
    amount: Decimal
    expected_at: datetime.date
    days_away: int


class SubscriptionTotals(BaseModel):
    active_count: int
    monthly_total: Decimal
    yearly_total: Decimal


# ── The panel (/wizard/subscriptions) ────────────────────────────────────────


class SubscriptionPanelItem(SubscriptionResponse):
    """A subscription as the panel lists it, with what may be done to it."""

    cadence_kind: CadenceKind = Field(
        description="`monthly` for 27 to 33 days, `yearly` for 350 to 380, else `days`"
    )
    can_mute: bool = Field(description="Only an active subscription can be muted")
    can_cancel: bool = Field(description="Only an active subscription can be cancelled")
    can_reactivate: bool = Field(
        description="A muted or cancelled subscription can be made active again"
    )
    notes_preview: str | None = Field(
        description="The note on one line, cut after 80 characters; null without a note"
    )
    notes_fold: bool = Field(
        description="Whether the note has more than its preview shows, so it can be opened"
    )


class SubscriptionCandidateResponse(BaseModel):
    """A recurring charge the detector found and nobody tracks or plans yet."""

    key: str = Field(description="Names the candidate in track, plan and dismiss")
    payee_id: int | None
    name: str = Field(description="The payee's name, or the merchant of the descriptions")
    amount: Decimal
    cadence_days: int
    cadence_kind: CadenceKind
    occurrences: int
    first_seen_at: datetime.date
    last_seen_at: datetime.date
    suggested_category_id: int | None = Field(
        description="The purpose a known merchant is filed under; null for one not known"
    )
    can_plan: bool = Field(description="A charge without an account cannot be planned")


class SubscriptionMerchantResponse(BaseModel):
    label: str
    total_spent: Decimal
    charges: int


class SubscriptionCategoryGroupResponse(BaseModel):
    """Charges filed under one category of the Subscriptions tree, by merchant."""

    category_id: int
    category_name: str
    total: Decimal = Field(description="The sum of the merchants' charges")
    merchants: list[SubscriptionMerchantResponse]


class SubscriptionCategoryOption(BaseModel):
    id: int
    label: str


class SubscriptionPanel(BaseModel):
    """Everything the Subscriptions panel shows, read after due changes have settled."""

    totals: SubscriptionTotals
    current: list[SubscriptionPanelItem] = Field(description="Active and muted, by name")
    cancelled: list[SubscriptionPanelItem] = Field(description="Cancelled, by name")
    renewals: list[RenewalRow] = Field(description="Active charges due in the next 30 days")
    candidates: list[SubscriptionCandidateResponse] = Field(
        description="Detected recurring charges, the largest first"
    )
    groups: list[SubscriptionCategoryGroupResponse] = Field(
        description="Charges of the last 90 days under the Subscriptions tree"
    )
    root_name: str | None = Field(description="The Subscriptions category, if there is one")
    categories: list[SubscriptionCategoryOption] = Field(
        description="The categories a subscription may be filed under, by name"
    )
    tree_ready: bool = Field(
        description="False while the Subscriptions tree lacks its purpose categories or still "
        "holds an unused billing-period one; `POST /subscriptions/category-tree` settles it"
    )
    window_days: int = Field(description="The detector window the answer used")


class SubscriptionTreeSetup(BaseModel):
    """The language the purpose categories are named in when they are added."""

    model_config = ConfigDict(extra="forbid")

    language: Annotated[str, StringConstraints(max_length=10)] = "en"


class SubscriptionCandidateAction(BaseModel):
    """A detected candidate, named by its key, found again over the same window."""

    model_config = ConfigDict(extra="forbid")

    key: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    window_days: _Window | None = None


class SubscriptionCandidateTrack(SubscriptionCandidateAction):
    category_id: _RowId | None = Field(
        default=None, description="Files the subscription and its matching past charges here"
    )


class SubscriptionPlanned(BaseModel):
    """The planned transaction made from a candidate."""

    planned_transaction_id: int
    name: str


class SubscriptionRefile(BaseModel):
    """File a subscription under a category and move its matching past charges there."""

    model_config = ConfigDict(extra="forbid")

    category_id: _RowId
    window_days: _Window | None = None


class SubscriptionRefileCount(BaseModel):
    charges: int = Field(description="How many past charges would move, or moved")


__all__ = [
    "CADENCE_MAX_DAYS",
    "CADENCE_MIN_DAYS",
    "DEFAULT_CADENCE_DAYS",
    "MAX_WINDOW_DAYS",
    "DetectorCandidate",
    "RenewalRow",
    "SubscriptionCandidateAction",
    "SubscriptionCandidateResponse",
    "SubscriptionCandidateTrack",
    "SubscriptionCategoryGroupResponse",
    "SubscriptionCategoryOption",
    "SubscriptionCreate",
    "SubscriptionMerchantResponse",
    "SubscriptionPanel",
    "SubscriptionPanelItem",
    "SubscriptionPlanned",
    "SubscriptionRefile",
    "SubscriptionRefileCount",
    "SubscriptionResponse",
    "SubscriptionTotals",
    "SubscriptionTreeSetup",
    "SubscriptionUpdate",
]
