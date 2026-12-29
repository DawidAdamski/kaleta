# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared constants for dashboard widgets."""

from __future__ import annotations

from decimal import Decimal

#: Savings-rate target drawn as the tick on the month card's pace bar. The
#: service holds it, so the savings-rate report and its API use the same one.
from kaleta.services.report_service import SAVINGS_RATE_TARGET_PCT as SAVINGS_RATE_TARGET_PCT

#: Share of plan above which a budget-variance row reads as expense rather
#: than warning. 110 = 10% past the budget; artboard 1c colours 115% and 139%
#: as expense and 106% as warning.
SEVERE_SPENT_PCT = Decimal("110")
