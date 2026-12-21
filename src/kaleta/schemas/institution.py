# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

from kaleta.models.institution import InstitutionType
from kaleta.schemas.fields import HexColor, OptionalText, StrippedText

__all__ = [
    "DEFAULT_INSTITUTION_COLOR",
    "InstitutionCreate",
    "InstitutionResponse",
    "InstitutionType",
    "InstitutionUpdate",
]


#: How an institution without a colour of its own is shown, everywhere. Not stored: an API
#: client that sends none gets none.
DEFAULT_INSTITUTION_COLOR = "#1976d2"


def _named(value: str | None) -> str | None:
    """A name that is sent must be one; leaving it out of an update is something else."""
    if not value:
        raise PydanticCustomError(
            "string_too_short",
            "An institution needs a name",
            {"message_key": "institutions.name_required"},
        )
    return value


def _typed(value: InstitutionType | None) -> InstitutionType:
    """The type may be left out of an update, but not taken away."""
    if value is None:
        raise PydanticCustomError(
            "blank", "The type must not be null", {"message_key": "errors.field.blank"}
        )
    return value


class _InstitutionDetails(BaseModel):
    """What a member may write about an institution besides its name. Blank means none."""

    color: HexColor = None
    website: OptionalText = Field(default=None, max_length=200)
    description: OptionalText = Field(default=None, max_length=500)


class InstitutionCreate(_InstitutionDetails):
    name: Annotated[StrippedText, AfterValidator(_named)] = Field(..., max_length=100)
    type: InstitutionType = InstitutionType.BANK


class InstitutionUpdate(_InstitutionDetails):
    # Not `StrippedText | None`: Pydantic then calls a long name "too many items".
    name: Annotated[OptionalText, AfterValidator(_named)] = Field(default=None, max_length=100)
    type: Annotated[InstitutionType | None, AfterValidator(_typed)] = None


class InstitutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str = Field(..., min_length=1, max_length=100)
    type: InstitutionType = InstitutionType.BANK
    color: str | None = Field(default=None, max_length=7)
    website: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    # True when a logo is stored; the bytes are fetched from GET /{id}/logo.
    has_logo: bool = False
    created_at: datetime
    updated_at: datetime
