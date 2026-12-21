# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import OptionalText, StrippedText
from kaleta.schemas.payee_identity import PayeeIdentityResponse


def _named(value: str | None) -> str | None:
    """A name that is sent must be one; leaving it out of an update is something else."""
    if not value:
        raise PydanticCustomError(
            "string_too_short", "A payee needs a name", {"message_key": "payees.name_required"}
        )
    return value


class _PayeeContact(BaseModel):
    """What a member may write about a payee besides its name. Blank means none."""

    website: OptionalText = Field(default=None, max_length=500)
    address: OptionalText = Field(default=None, max_length=300)
    city: OptionalText = Field(default=None, max_length=100)
    country: OptionalText = Field(default=None, max_length=100)
    email: OptionalText = Field(default=None, max_length=200)
    phone: OptionalText = Field(default=None, max_length=50)
    notes: OptionalText = Field(default=None, max_length=500)


class PayeeCreate(_PayeeContact):
    name: Annotated[StrippedText, AfterValidator(_named)] = Field(..., max_length=200)


class PayeeUpdate(_PayeeContact):
    name: Annotated[StrippedText | None, AfterValidator(_named)] = Field(
        default=None, max_length=200
    )


#: An id the database can hold; a larger one would fail there instead of here.
_PayeeId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class PayeeMerge(BaseModel):
    keep_id: _PayeeId = Field(..., description="ID of the payee to keep")
    merge_ids: list[_PayeeId] = Field(
        ..., min_length=1, max_length=1000, description="IDs of payees to merge into keep_id"
    )
    new_name: OptionalText = Field(
        default=None,
        max_length=200,
        description="Rename keep_id to this in the same merge; omitted or blank keeps its name",
    )


class PayeeLastUsed(BaseModel):
    """What a payee was last booked as — the learned default for a new entry."""

    category_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)


class PayeeResponse(BaseModel):
    """A stored payee. No rules of the forms above: an old row stays readable."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: str | None
    address: str | None
    city: str | None
    country: str | None
    email: str | None
    phone: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PayeeListItemResponse(PayeeResponse):
    """A payee in the list, with what a row shows about it."""

    transaction_count: int = Field(description="How many transactions name this payee")
    identities: list[PayeeIdentityResponse] = Field(
        description="The spellings bank data uses for it, oldest first"
    )


class PayeeGroupItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    transaction_count: int


class PayeeGroupResponse(BaseModel):
    """Payees that look like one merchant, and which of them a merge would best keep."""

    model_config = ConfigDict(from_attributes=True)

    keeper_id: int = Field(
        description="The payee with the most transactions, the lowest id on a tie"
    )
    items: list[PayeeGroupItemResponse]
