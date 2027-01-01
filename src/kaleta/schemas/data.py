# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Data: clearing the family's data, restoring it, and example data."""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from pydantic_core import PydanticCustomError

#: The word a member types to clear everything; nothing else will do, not even ``delete``.
CLEAR_CONFIRMATION = "DELETE"


def _the_word(value: str) -> str:
    if value != CLEAR_CONFIRMATION:
        raise PydanticCustomError(
            "clear_confirmation",
            "Type DELETE to clear all data",
            {"message_key": "errors.data.clear_confirm", "word": CLEAR_CONFIRMATION},
        )
    return value


class ClearDataRequest(BaseModel):
    """The typed confirmation, checked here and not only by the page's button."""

    confirm: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=20), AfterValidator(_the_word)
    ]


class RestoreResponse(BaseModel):
    """Rows restored per table, and all of them together."""

    tables: dict[str, int]
    total: int


class SeedFeature(BaseModel):
    """One button of the Example data card."""

    key: str
    label_key: str
    #: A Material icon name.
    icon: str
    #: Rows of example data the feature already holds; ``0`` when it has none.
    rows: int


class SeedStatusResponse(BaseModel):
    #: In the order the seeders run, which is the order the card shows.
    features: list[SeedFeature]


class SeedRequest(BaseModel):
    """The features to fill in; what they stand on is filled in as well."""

    keys: list[Annotated[str, StringConstraints(max_length=40)]] = Field(
        ..., min_length=1, max_length=40
    )


class SeedOutcomeResponse(BaseModel):
    key: str
    #: Rows added per table.
    counts: dict[str, int]
    #: The feature had example data already, so nothing was written.
    skipped: bool
    total: int


class SeedResponse(BaseModel):
    outcomes: list[SeedOutcomeResponse]
    #: Rows written by the features that were not skipped.
    written: int
    skipped: list[str]


class SeedResetResponse(BaseModel):
    """The demo reset: rows per table after the wipe, and the transactions among them."""

    tables: dict[str, int]
    transactions: int
