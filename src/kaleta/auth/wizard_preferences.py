# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the financial wizard keeps for this browser, in its session storage.

The keys are the ones the NiceGUI pages have always written: the wizard hub,
the dashboard's "Needs attention" banner (``views/dashboard_widgets/wizard_actions.py``)
and Settings' reset (``views/settings/features_tab.py``). While both halves of the
app run, the SPA reads and writes the same keys through the API, so a suggestion
dismissed on one half is gone on the other.
"""

from __future__ import annotations

from nicegui import app

from kaleta.schemas.wizard_hub import MentorKey

__all__ = ["WizardPreferenceStore"]

DISMISSED_KEY = "wizard_mentor_dismissed"
SETUP_OPEN_KEY = "wizard_onboarding_open"


class WizardPreferenceStore:
    """Reads and writes the wizard's keys of ``app.storage.user``."""

    @staticmethod
    def dismissed() -> frozenset[str]:
        """The suggestions dismissed in this browser."""
        stored = app.storage.user.get(DISMISSED_KEY)
        if not isinstance(stored, list):
            return frozenset()
        return frozenset(key for key in stored if isinstance(key, str))

    @classmethod
    def dismiss(cls, key: MentorKey) -> None:
        app.storage.user[DISMISSED_KEY] = sorted(cls.dismissed() | {key.value})

    @staticmethod
    def restore_all() -> None:
        """Bring every dismissed suggestion back, as Settings' reset does."""
        app.storage.user[DISMISSED_KEY] = []

    @staticmethod
    def setup_open() -> bool | None:
        """Whether the member opened or closed the Setup section; ``None`` if never."""
        stored = app.storage.user.get(SETUP_OPEN_KEY)
        return stored if isinstance(stored, bool) else None

    @staticmethod
    def keep_setup_open(is_open: bool) -> None:
        app.storage.user[SETUP_OPEN_KEY] = is_open
