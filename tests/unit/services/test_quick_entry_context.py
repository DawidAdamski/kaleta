# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for the remembered quick-entry context and the stored ledger preferences.

Covers: KAL-QIK-002
"""

from __future__ import annotations

import datetime

import pytest

from kaleta.core.weeks import WeekStartMode, coerce_mode
from kaleta.services.ledger_preferences import LedgerPreferences, QuickEntryContext

TODAY = datetime.date(2026, 7, 5)


def test_date_is_kept_on_the_day_it_was_saved() -> None:
    ctx = QuickEntryContext(account_id=1, date=datetime.date(2026, 7, 1), saved_on=TODAY)
    assert ctx.date_for(TODAY) == datetime.date(2026, 7, 1)


def test_date_falls_back_to_today_on_a_later_day() -> None:
    ctx = QuickEntryContext(
        account_id=1, date=datetime.date(2026, 7, 1), saved_on=datetime.date(2026, 7, 4)
    )
    assert ctx.date_for(TODAY) == TODAY


def test_nothing_remembered_means_today_and_fallback_account() -> None:
    ctx = QuickEntryContext.from_raw(None)
    assert ctx.date_for(TODAY) == TODAY
    assert ctx.account_for([1, 2], preferred_id=2) == 2


def test_remembered_account_wins_while_it_exists() -> None:
    ctx = QuickEntryContext(account_id=1, date=None, saved_on=None)
    assert ctx.account_for([1, 2], preferred_id=2) == 1


def test_deleted_account_falls_back() -> None:
    ctx = QuickEntryContext(account_id=9, date=None, saved_on=None)
    assert ctx.account_for([1, 2], preferred_id=2) == 2


def test_round_trip_through_storage_shape() -> None:
    ctx = QuickEntryContext(account_id=3, date=datetime.date(2026, 7, 5), saved_on=TODAY)
    assert QuickEntryContext.from_raw(ctx.to_raw()) == ctx


def test_malformed_storage_is_ignored() -> None:
    ctx = QuickEntryContext.from_raw({"account_id": "x", "date": "not-a-date", "saved_on": 5})
    assert ctx == QuickEntryContext(account_id=None, date=None, saved_on=None)


def test_without_a_valid_preference_the_first_account_is_taken() -> None:
    ctx = QuickEntryContext(account_id=9, date=None, saved_on=None)
    assert ctx.account_for([4, 1, 2], preferred_id=7) == 4
    assert ctx.account_for([4, 1, 2], preferred_id=None) == 4


def test_no_account_means_none() -> None:
    ctx = QuickEntryContext(account_id=1, date=None, saved_on=None)
    assert ctx.account_for([], preferred_id=1) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 50), (200, 200), ("500", 500), (100.0, 100), (25, 50), ("x", 50), (True, 50)],
)
def test_a_stored_page_size_reads_as_an_offered_one(raw: object, expected: int) -> None:
    assert LedgerPreferences.page_size(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"), [(None, "none"), ("week", "week"), ("Month", "none"), (3, "none")]
)
def test_a_stored_grouping_reads_as_an_offered_one(raw: object, expected: str) -> None:
    assert LedgerPreferences.grouping(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [(None, 7), (0, 0), ("30", 30), (14, 7), (False, 7)])
def test_stored_upcoming_days_read_as_an_offered_window(raw: object, expected: int) -> None:
    assert LedgerPreferences.upcoming_days(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"), [(None, None), (3, 3), ("12", 12), (0, None), (-1, None), ("x", None)]
)
def test_a_stored_default_account_reads_as_an_id_or_none(raw: object, expected: int | None) -> None:
    assert LedgerPreferences.account_id(raw) == expected


def test_the_week_start_has_one_definition() -> None:
    """The ledger's bands and Settings read the same mode (``kaleta.core.weeks``)."""
    assert coerce_mode("month_day_1") is WeekStartMode.MONTH_DAY_1
    assert coerce_mode("sunday") is WeekStartMode.ISO_MONDAY
