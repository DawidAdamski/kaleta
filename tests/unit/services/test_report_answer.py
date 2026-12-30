# SPDX-License-Identifier: AGPL-3.0-or-later
"""The engine's labels as the run answer names them: a kind and a value.

Covers: KAL-RPT-019
"""

from __future__ import annotations

import pytest

from kaleta.schemas.report import Dimension
from kaleta.services.report_answer import label_of
from kaleta.services.saved_report_service import (
    NO_INSTITUTION_LABEL,
    OTHER_ROW_LABEL,
    TYPE_LABEL_PREFIX,
    UNCATEGORISED_LABEL,
    WEEKDAY_LABEL_PREFIX,
)


@pytest.mark.parametrize(
    ("raw", "axis", "kind", "value"),
    [
        (UNCATEGORISED_LABEL, "category", "uncategorised", ""),
        (NO_INSTITUTION_LABEL, "institution", "no_institution", ""),
        (OTHER_ROW_LABEL, "category", "other", ""),
        (f"{WEEKDAY_LABEL_PREFIX}3", "weekday", "weekday", "3"),
        (f"{TYPE_LABEL_PREFIX}income", "type", "type", "income"),
        ("Jedzenie", "category", "category", "Jedzenie"),
        ("mKonto", "account", "text", "mKonto"),
        ("2026-03", None, "text", "2026-03"),
    ],
)
def test_each_engine_label_has_its_kind(
    raw: str, axis: Dimension | None, kind: str, value: str
) -> None:
    label = label_of(raw, axis)
    assert (label.kind, label.value) == (kind, value)
