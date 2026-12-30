# SPDX-License-Identifier: AGPL-3.0-or-later
"""The import page's request and response types (plan ``spa-import-wave-b``)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kaleta.schemas.imports import ImportColumnMapping, ImportProfile
from kaleta.services.import_profiles import BANK_PROFILES, has_accepted_extension
from kaleta.services.import_service import ColumnMapping


def test_the_profile_enum_names_every_registered_format() -> None:
    assert [profile.value for profile in ImportProfile] == [spec.key for spec in BANK_PROFILES]


def test_a_mapping_is_sent_only_when_it_names_a_column() -> None:
    assert ImportColumnMapping().names_a_column() is False
    assert ImportColumnMapping(date_format="%d.%m.%Y").names_a_column() is False
    assert ImportColumnMapping(credit=0).names_a_column() is True


def test_the_mapping_round_trips_through_the_services_one() -> None:
    sent = ImportColumnMapping(
        date=0, debit=3, credit=4, description=1, decimal_separator=",", date_format="%d.%m.%Y"
    )
    service = ColumnMapping.from_dict(sent.model_dump())
    assert ImportColumnMapping.model_validate(service.to_dict()) == sent


@pytest.mark.parametrize("field", ["date", "amount", "notes", "counterparty_account"])
def test_a_column_is_never_negative(field: str) -> None:
    with pytest.raises(ValidationError):
        ImportColumnMapping.model_validate({field: -1})


@pytest.mark.parametrize(
    ("name", "accepted"),
    [
        ("wyciag.csv", True),
        ("WYCIAG.CSV", True),
        ("statement.xlsx", True),
        ("konto.mt940", True),
        ("konto.940", True),
        ("konto.sta", True),
        ("wise.qif", True),
        ("wyciag.pdf", False),
        ("wyciag.csv.exe", False),
        ("csv", False),
    ],
)
def test_the_accepted_extensions(name: str, accepted: bool) -> None:
    assert has_accepted_extension(name) is accepted
