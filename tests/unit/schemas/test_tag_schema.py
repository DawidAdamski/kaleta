# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a tag's fields keep of what a member types, and what they refuse."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kaleta.schemas.tag import TagCreate, TagResponse, TagUpdate


@pytest.mark.parametrize("schema", [TagCreate, TagUpdate])
def test_text_is_stripped_and_blank_becomes_null(schema: type[TagCreate | TagUpdate]) -> None:
    tag = schema(name="  Wakacje ", icon=" flight ", description="   ", color="")
    assert tag.model_dump() == {
        "name": "Wakacje",
        "icon": "flight",
        "description": None,
        "color": None,
    }


def test_the_length_is_that_of_the_stripped_text() -> None:
    assert TagCreate(name=f"  {'x' * 50}  ").name == "x" * 50
    with pytest.raises(ValidationError, match="at most 50"):
        TagCreate(name="x" * 51)
    with pytest.raises(ValidationError, match="at most 255"):
        TagCreate(name="Wakacje", description="x" * 256)


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("#42A5F5", "#42A5F5"),
        (" #42a5f5 ", "#42a5f5"),
        # A colour picker adds the opacity.
        ("#42A5F5CC", "#42A5F5"),
        ("#fa0", "#fa0"),
        (None, None),
        ("  ", None),
    ],
)
def test_a_colour_that_is_kept(typed: str | None, kept: str | None) -> None:
    assert TagCreate(name="Wakacje", color=typed).color == kept
    assert TagUpdate(color=typed).color == kept


@pytest.mark.parametrize(
    "typed", ["red", "42A5F5", "#42A5F", "#gggggg", "#", "rgb(1,2,3)", "#42A5F5zz", "#abcdef; x"]
)
def test_a_colour_that_is_refused(typed: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TagCreate(name="Wakacje", color=typed)
    error = refusal.value.errors()[0]
    assert (error["type"], error["loc"]) == ("hex_color", ("color",))


@pytest.mark.parametrize("typed", ["flight", "credit_card", "mdi-car", " home "])
def test_an_icon_name_that_is_kept(typed: str) -> None:
    assert TagCreate(name="Wakacje", icon=typed).icon == typed.strip()


@pytest.mark.parametrize("typed", ["img:https://example.com/a.png", "svguse:/a.svg#b", "two words"])
def test_an_icon_that_is_not_a_name_is_refused(typed: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TagCreate(name="Wakacje", icon=typed)
    error = refusal.value.errors()[0]
    assert (error["type"], error["loc"]) == ("icon_name", ("icon",))


def test_a_field_that_is_not_sent_stays_unset() -> None:
    """The service writes only the fields that were sent."""
    assert TagUpdate(name="Urlop").model_dump(exclude_unset=True) == {"name": "Urlop"}
    assert TagUpdate(icon="").model_dump(exclude_unset=True) == {"icon": None}


def test_an_old_row_that_breaks_the_rules_can_still_be_read() -> None:
    old = TagResponse(id=1, name=" x ", color="red", icon="", description="")
    assert (old.name, old.color, old.icon) == (" x ", "red", "")
