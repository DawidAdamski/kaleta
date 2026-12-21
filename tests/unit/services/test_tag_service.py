# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for TagService."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.tag import Tag
from kaleta.schemas.tag import TagCreate, TagResponse, TagUpdate
from kaleta.services import TagService


async def test_a_second_tag_with_the_same_name_is_refused_at_its_field(
    session: AsyncSession,
) -> None:
    service = TagService(session)
    await service.create(TagCreate(name="Wakacje"))
    with pytest.raises(ConflictError) as refusal:
        await service.create(TagCreate(name=" Wakacje "))
    error = refusal.value
    assert (error.message_key, error.params, error.field) == (
        "errors.tag.name_taken",
        {"name": "Wakacje"},
        "name",
    )


async def test_a_blank_name_is_refused_at_its_field(session: AsyncSession) -> None:
    with pytest.raises(ValidationError) as refusal:
        await TagService(session).create(TagCreate(name="  "))
    assert (refusal.value.message_key, refusal.value.field) == ("tags.name_required", "name")


async def test_a_stored_colour_that_is_no_longer_accepted_is_listed_and_kept(
    session: AsyncSession,
) -> None:
    """Rows from before the format rule stay readable, and a rename leaves them alone."""
    old = Tag(name="Stary", color="red", icon="", description="")
    session.add(old)
    await session.commit()
    service = TagService(session)

    assert [TagResponse.model_validate(tag).color for tag in await service.list()] == ["red"]
    renamed = await service.update(old.id, TagUpdate(name="Starszy"))
    assert renamed is not None
    assert (renamed.name, renamed.color) == ("Starszy", "red")
