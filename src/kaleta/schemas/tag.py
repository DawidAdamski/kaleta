# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from kaleta.schemas.fields import HexColor, IconName, OptionalText, StrippedText


class TagCreate(BaseModel):
    name: StrippedText = Field(..., max_length=50)
    color: HexColor = None
    icon: IconName = Field(default=None, max_length=50)
    description: OptionalText = Field(default=None, max_length=255)


class TagUpdate(BaseModel):
    name: StrippedText | None = Field(default=None, max_length=50)
    color: HexColor = None
    icon: IconName = Field(default=None, max_length=50)
    description: OptionalText = Field(default=None, max_length=255)


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str | None
    icon: str | None
    description: str | None
