# SPDX-License-Identifier: AGPL-3.0-or-later
"""The member's privacy choices and diagnostics, as this browser's session storage keeps them.

The keys are the ones Settings (NiceGUI) has always written, so a choice made on
either half of the app reads the same on the other.
"""

from __future__ import annotations

from contextlib import suppress

from nicegui import app

__all__ = ["DEFAULT_EVENTS_ENABLED", "PrivacyPreferenceStore", "SessionDiagnostics"]

EVENTS_ENABLED_KEY = "events_enabled"
#: Capture is on until the member turns it off (``docs/privacy.md``).
DEFAULT_EVENTS_ENABLED = True

#: Keys whose values the debug report may show: the ones the member picked
#: themselves on the General and Features tabs. Every other key is listed by
#: the type of its value only (``SessionDiagnostics.storage_types``).
FEATURE_KEYS = (
    "language",
    "currency",
    "date_format",
    "number_format",
    "week_start",
    "week_start_mode",
    "budget_month_start_day",
    "transactions_upcoming_days",
    "transfer_pairing_days",
    "transfer_amount_tolerance",
    "payee_dedupe_max_distance",
    "payee_automerge_enabled",
    "payee_automerge_threshold",
    "subscriptions_detector_days",
    "housekeeping_duplicate_days",
    "auto_post_due_on_startup",
    "import_skip_duplicates_default",
    EVENTS_ENABLED_KEY,
)


class PrivacyPreferenceStore:
    """Reads and writes the member's opt-out from anonymous error events."""

    @staticmethod
    def events_enabled() -> bool:
        return bool(app.storage.user.get(EVENTS_ENABLED_KEY, DEFAULT_EVENTS_ENABLED))

    @staticmethod
    def save_events_enabled(enabled: bool) -> None:
        app.storage.user[EVENTS_ENABLED_KEY] = enabled

    @staticmethod
    def events_enabled_if_known() -> bool | None:
        """The choice of the browser behind this request; ``None`` without one.

        For error capture, which must never fail on storage trouble: NiceGUI
        reports unusable storage as RuntimeError, KeyError or AssertionError.
        """
        with suppress(RuntimeError, KeyError, AssertionError):
            return PrivacyPreferenceStore.events_enabled()
        return None


class SessionDiagnostics:
    """What the debug report may say about this browser's session storage."""

    @staticmethod
    def storage_types() -> dict[str, str]:
        """Every key the session holds, named with the type of its value, never the value."""
        with suppress(RuntimeError, KeyError, AssertionError):
            stored = app.storage.user
            return {str(key): type(stored.get(key)).__name__ for key in sorted(stored.keys())}
        return {}

    @staticmethod
    def feature_values() -> dict[str, str]:
        """The values of :data:`FEATURE_KEYS` that are set; none of them is a secret."""
        with suppress(RuntimeError, KeyError, AssertionError):
            stored = app.storage.user
            return {key: str(stored.get(key)) for key in FEATURE_KEYS if key in stored}
        return {}
