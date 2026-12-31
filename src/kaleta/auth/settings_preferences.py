# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings' General, Appearance and Features preferences in this browser's session.

The keys are the ones Settings (NiceGUI) has always written, so a value a member set
before the API existed reads the same. Moving them to the database is a question of
its own (``spa-session-store``). What a stored value means is decided by the readers
in the services (``month_start_day``, ``auto_merge_threshold``, …).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from nicegui import app

from kaleta.auth.budget_month import START_DAY_KEY as BUDGET_MONTH_START_DAY_KEY
from kaleta.auth.budget_month import BudgetMonthStore
from kaleta.services.payee_merge_service import auto_merge_threshold

__all__ = ["AutoMergePreference", "SettingsPreferenceStore"]

LANGUAGE_KEY = "language"
CURRENCY_KEY = "currency"
AUTO_POST_KEY = "auto_post_due_on_startup"
AUTOMERGE_ENABLED_KEY = "payee_automerge_enabled"
AUTOMERGE_THRESHOLD_KEY = "payee_automerge_threshold"

#: Due planned transactions are posted on a session's start only when asked to.
DEFAULT_AUTO_POST_DUE_ON_STARTUP = False
#: Merging payees on its own is opt-in: members turn it on once they trust it.
DEFAULT_PAYEE_AUTOMERGE_ENABLED = False


@dataclass(frozen=True)
class AutoMergePreference:
    """Whether the merge scan merges on its own, and from which confidence."""

    enabled: bool
    threshold: float

    @property
    def scan_threshold(self) -> float | None:
        """What ``PayeeMergeService.scan`` takes: ``None`` only proposes."""
        return self.threshold if self.enabled else None


class SettingsPreferenceStore:
    """Reads and writes the keys of the three tabs in ``app.storage.user``."""

    @staticmethod
    def budget_month_start_day() -> int:
        return BudgetMonthStore.start_day()

    @staticmethod
    def auto_post_due_on_startup() -> bool:
        return bool(app.storage.user.get(AUTO_POST_KEY, DEFAULT_AUTO_POST_DUE_ON_STARTUP))

    @staticmethod
    def auto_merge() -> AutoMergePreference:
        stored = app.storage.user
        return AutoMergePreference(
            enabled=bool(stored.get(AUTOMERGE_ENABLED_KEY, DEFAULT_PAYEE_AUTOMERGE_ENABLED)),
            threshold=auto_merge_threshold(stored.get(AUTOMERGE_THRESHOLD_KEY)),
        )

    @staticmethod
    def save(
        *,
        language: str | None = None,
        currency: str | None = None,
        budget_month_start_day: int | None = None,
        payee_dedupe_max_distance: int | None = None,
        housekeeping_duplicate_days: int | None = None,
        subscriptions_detector_days: int | None = None,
        payment_calendar_overdue_days: int | None = None,
        auto_post_due_on_startup: bool | None = None,
        import_skip_duplicates_default: bool | None = None,
        transfer_pairing_days: int | None = None,
        transfer_amount_tolerance: Decimal | None = None,
        payee_automerge_enabled: bool | None = None,
        payee_automerge_threshold: float | None = None,
    ) -> None:
        """Keep what is given; ``None`` leaves a preference as it is.

        The tolerance is kept as text with two places, as Settings always kept it.
        """
        given: dict[str, object] = {
            LANGUAGE_KEY: language,
            CURRENCY_KEY: currency,
            BUDGET_MONTH_START_DAY_KEY: budget_month_start_day,
            "payee_dedupe_max_distance": payee_dedupe_max_distance,
            "housekeeping_duplicate_days": housekeeping_duplicate_days,
            "subscriptions_detector_days": subscriptions_detector_days,
            "payment_calendar_overdue_days": payment_calendar_overdue_days,
            AUTO_POST_KEY: auto_post_due_on_startup,
            "import_skip_duplicates_default": import_skip_duplicates_default,
            "transfer_pairing_days": transfer_pairing_days,
            "transfer_amount_tolerance": (
                f"{transfer_amount_tolerance:.2f}"
                if transfer_amount_tolerance is not None
                else None
            ),
            AUTOMERGE_ENABLED_KEY: payee_automerge_enabled,
            AUTOMERGE_THRESHOLD_KEY: payee_automerge_threshold,
        }
        app.storage.user.update({key: value for key, value in given.items() if value is not None})
