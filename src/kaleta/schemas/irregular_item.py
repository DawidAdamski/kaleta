# SPDX-License-Identifier: AGPL-3.0-or-later
"""The irregular-expenses fund's items and its funding plan (``funds-irregular-items``)."""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, computed_field

from kaleta.core.irregular import monthly_contribution
from kaleta.models.irregular_suggestion_dismissal import IrregularSourceKind

__all__ = [
    "DerivedFundItem",
    "IrregularContributionPreview",
    "IrregularEntryKind",
    "IrregularFoldedGroups",
    "IrregularFundEntry",
    "IrregularFundGroup",
    "IrregularFundHistory",
    "IrregularFundPlan",
    "IrregularFundingCreate",
    "IrregularFundingProposal",
    "IrregularFundingResult",
    "IrregularFundingState",
    "IrregularGroupKind",
    "IrregularItemCreate",
    "IrregularItemResponse",
    "IrregularItemUpdate",
    "IrregularPaymentCreate",
    "IrregularPaymentLink",
    "IrregularSourceKind",
    "IrregularSuggestion",
    "IrregularSuggestionAccept",
    "IrregularSuggestionDismiss",
    "IrregularSuggestionEvidence",
    "IrregularSuggestionLink",
    "IrregularSuggestionOverrides",
]

_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]

#: The most folded groups one fund's page keeps for a browser.
MAX_FOLDED_GROUPS = 200
_GroupKey = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class IrregularItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    yearly_amount: Decimal = Field(..., gt=0, decimal_places=2)
    due_month: int | None = Field(default=None, ge=1, le=12)
    category_id: int | None = None
    #: The payment schedule the item reserves money for (at most one of the two).
    source_subscription_id: int | None = None
    source_planned_id: int | None = None


class IrregularItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    yearly_amount: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    due_month: int | None = Field(default=None, ge=1, le=12)
    category_id: int | None = None
    #: Set: "link to an existing item"; ``None``: unlink. Left out: unchanged.
    source_subscription_id: int | None = None
    source_planned_id: int | None = None


class IrregularItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fund_id: int
    name: str
    yearly_amount: Decimal
    due_month: int | None
    category_id: int | None
    source_subscription_id: int | None = None
    source_planned_id: int | None = None
    #: Its month is this one or the next, on the server's date. Filled by the
    #: plan and the item list.
    due_soon: bool = False

    @computed_field  # type: ignore[prop-decorator]
    @property
    def monthly_contribution(self) -> Decimal:
        """A tenth of the yearly amount (``kaleta.core.irregular``)."""
        return monthly_contribution(self.yearly_amount)


class DerivedFundItem(BaseModel):
    """A fund line whose yearly amount is owned by another feature.

    Not a stored ``IrregularItem``: it has no id and is read-only here — the
    yearly gifts total surfaces as one of these so gifts are set aside the same
    ÷10-a-month way as a real item, while gifts stay editable only on their own
    page. ``source`` names the owning feature (e.g. ``"gifts"``).
    """

    source: str
    yearly_amount: Decimal
    #: How the page names the line, explains it, and where it is edited; ``None``
    #: for a source this version does not know (the page shows ``source``).
    label_key: str | None = None
    hint_key: str | None = None
    href: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def monthly_contribution(self) -> Decimal:
        """A tenth of the yearly amount — the same rule as a stored item."""
        return monthly_contribution(self.yearly_amount)


class IrregularGroupKind(enum.StrEnum):
    CATEGORY = "category"
    OTHER = "other"
    DERIVED = "derived"


class IrregularFundGroup(BaseModel):
    """The fund's rows under one top-level category (or "other", or a derived line).

    ``monthly_total`` is the sum of the rows' own rounded contributions, so the
    groups add up exactly to the plan's ``monthly_total``.
    """

    #: ``category:<root_id>``, ``other`` or ``derived:<source>``.
    key: str
    kind: IrregularGroupKind
    #: The root category's id for a ``category`` group; ``None`` otherwise.
    category_id: int | None = None
    #: The root category's name for a ``category`` group; ``None`` otherwise
    #: (the view words the others itself).
    label: str | None = None
    #: The message that names a group without a ``label``: "Other", or the
    #: derived line's own name.
    label_key: str | None = None
    item_ids: list[int] = []
    derived_sources: list[str] = []
    yearly_total: Decimal
    monthly_total: Decimal
    #: The month among the rows that comes next, counting this month as the
    #: nearest; ``None`` when no row has a month.
    next_due_month: int | None = None


class IrregularFundPlan(BaseModel):
    """One irregular fund's items, and what they ask for each month."""

    fund_id: int
    fund_name: str
    backing_account_id: int | None
    items: list[IrregularItemResponse]
    #: Lines whose yearly amount comes from another feature (e.g. the gifts
    #: total); folded into the totals below but kept apart so the view renders
    #: them read-only.
    derived_items: list[DerivedFundItem] = []
    #: The rows above, grouped by top-level category, largest yearly sum first.
    groups: list[IrregularFundGroup] = []
    yearly_total: Decimal
    monthly_total: Decimal
    #: What the fund holds: its account's balance, from the ledger.
    balance: Decimal = Decimal("0.00")
    #: An archived fund keeps its page, read only: every write is refused.
    is_archived: bool = False
    backing_account_name: str | None = None
    #: Whether the monthly transfer can be proposed, and from when.
    funding: IrregularFundingProposal | None = None


class IrregularFundingState(enum.StrEnum):
    """Why the funding proposal is or is not offered (``KAL-IRR-003``)."""

    NEEDS_ACCOUNT = "needs_account"
    NEEDS_ITEMS = "needs_items"
    NEEDS_SOURCE = "needs_source"
    READY = "ready"


class IrregularFundingProposal(BaseModel):
    state: IrregularFundingState
    #: The default first transfer: the first day of next month.
    start_date: datetime.date


class IrregularFundingCreate(BaseModel):
    """Accepting the funding proposal: a monthly transfer into the fund's account."""

    from_account_id: _RowId
    #: ``None``: the first day of next month, on the server.
    start_date: datetime.date | None = None


class IrregularFundingResult(BaseModel):
    """The planned transfer the proposal created, or refreshed in place."""

    planned_transaction_id: int
    amount: Decimal
    #: ``True`` when an existing transfer took the new amount (``KAL-IRR-006``).
    refreshed: bool


class IrregularPaymentCreate(BaseModel):
    """A payment out of the fund: of one item, or (``item_id`` ``None``) an unplanned cost."""

    item_id: _RowId | None = None
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    date: datetime.date
    description: str = Field(default="", max_length=500)
    #: ``None``: the item's own category.
    category_id: _RowId | None = None


class IrregularPaymentLink(BaseModel):
    """Which item a payment from the fund paid; ``None`` makes it unplanned."""

    item_id: _RowId | None = None


class IrregularEntryKind(enum.StrEnum):
    CONTRIBUTION = "contribution"
    PAYMENT = "payment"
    UNPLANNED = "unplanned"
    WITHDRAWAL = "withdrawal"


class IrregularFundEntry(BaseModel):
    """One row of the fund's history: a movement on its account."""

    transaction_id: int
    date: datetime.date
    description: str
    #: Signed: money into the fund is positive, out of it negative.
    amount: Decimal
    kind: IrregularEntryKind
    item_id: int | None = None
    item_name: str | None = None


class IrregularFundHistory(BaseModel):
    """The latest movements on the fund's account, newest first."""

    entries: list[IrregularFundEntry]
    #: The most rows the history shows; the balance counts them all.
    limit: int
    #: Older movements exist beyond ``limit``.
    has_more: bool


class IrregularContributionPreview(BaseModel):
    """What a yearly amount asks for each month, before it is saved."""

    yearly_amount: Decimal
    monthly_contribution: Decimal


class IrregularFoldedGroups(BaseModel):
    """The groups of a fund's page this browser keeps folded (``KAL-IRR-007``)."""

    groups: list[_GroupKey] = Field(default=[], max_length=MAX_FOLDED_GROUPS)


# ── Suggestions (Stage 2a of ``irregular-fund-panel``) ───────────────────────


class IrregularSuggestionEvidence(BaseModel):
    """Why the item is suggested, as an i18n key and its parameters."""

    message_key: str
    params: dict[str, str] = {}


class IrregularSuggestion(BaseModel):
    """A fund item Kaleta proposes from a payment schedule it already holds.

    Nothing is created until the user accepts it; accepting changes nothing in
    the source.
    """

    source_kind: IrregularSourceKind
    source_id: int
    name: str
    yearly_amount: Decimal
    due_month: int | None = None
    #: The source's category, or ``None`` when it sits in the Subscriptions
    #: tree (every accepted item would otherwise form one "Subscriptions" group).
    category_id: int | None = None
    evidence: IrregularSuggestionEvidence
    #: The Stage 1 group it would join: ``category:<root_id>`` or ``other``,
    #: with the root category's name (``None`` for ``other``).
    group_key: str = "other"
    group_label: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def monthly_contribution(self) -> Decimal:
        """A tenth of the yearly amount — the same rule as a stored item."""
        return monthly_contribution(self.yearly_amount)


class IrregularSuggestionOverrides(BaseModel):
    """What the user changed in the accept dialog; anything left out is the server's."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    yearly_amount: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    due_month: int | None = Field(default=None, ge=1, le=12)
    category_id: int | None = None


class IrregularSuggestionAccept(BaseModel):
    source_kind: IrregularSourceKind
    source_id: int
    overrides: IrregularSuggestionOverrides = IrregularSuggestionOverrides()


class IrregularSuggestionDismiss(BaseModel):
    source_kind: IrregularSourceKind
    source_id: int


class IrregularSuggestionLink(BaseModel):
    """Link a suggested source to an item the fund already has, instead of a new one."""

    source_kind: IrregularSourceKind
    source_id: _RowId
    item_id: _RowId
