# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ranges Settings may write, against the readers that clean up what was kept."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kaleta.schemas.auth import DisplayPreferencesUpdate
from kaleta.services.budget_service import month_start_day
from kaleta.services.dedupe_service import (
    DUPLICATE_TX_SCAN_DAYS_MAX,
    PAYEE_MAX_DISTANCE_MAX,
    PAYEE_MAX_DISTANCE_MIN,
)
from kaleta.services.payee_merge_service import (
    AUTO_MERGE_THRESHOLD_MAX,
    AUTO_MERGE_THRESHOLD_MIN,
    DEFAULT_AUTO_MERGE_THRESHOLD,
    auto_merge_threshold,
)
from kaleta.services.planned_transaction_service import MAX_OVERDUE_DAYS
from kaleta.services.subscription_service import MAX_WINDOW_DAYS


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("payee_dedupe_max_distance", PAYEE_MAX_DISTANCE_MIN, PAYEE_MAX_DISTANCE_MAX),
        ("housekeeping_duplicate_days", 30, DUPLICATE_TX_SCAN_DAYS_MAX),
        ("subscriptions_detector_days", 30, MAX_WINDOW_DAYS),
        ("payment_calendar_overdue_days", 1, MAX_OVERDUE_DAYS),
        ("budget_month_start_day", month_start_day(0), month_start_day(99)),
        ("payee_automerge_threshold", AUTO_MERGE_THRESHOLD_MIN, AUTO_MERGE_THRESHOLD_MAX),
    ],
)
def test_a_request_takes_what_the_reader_keeps_and_nothing_past_it(
    field: str, low: float, high: float
) -> None:
    DisplayPreferencesUpdate.model_validate({field: low})
    DisplayPreferencesUpdate.model_validate({field: high})
    step = 0.01 if isinstance(low, float) else 1
    for outside in (low - step, high + step):
        with pytest.raises(ValidationError):
            DisplayPreferencesUpdate.model_validate({field: outside})


@pytest.mark.parametrize(
    ("stored", "read"),
    [
        (0.876, 0.88),
        (0.5, 0.8),
        (1.2, 0.99),
        ("0.9", 0.9),
        (None, DEFAULT_AUTO_MERGE_THRESHOLD),
        (True, DEFAULT_AUTO_MERGE_THRESHOLD),
        ("much", DEFAULT_AUTO_MERGE_THRESHOLD),
        (float("nan"), DEFAULT_AUTO_MERGE_THRESHOLD),
    ],
)
def test_a_stored_threshold_reads_in_range(stored: object, read: float) -> None:
    assert auto_merge_threshold(stored) == read
