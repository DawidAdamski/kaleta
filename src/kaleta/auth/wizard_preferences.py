# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the financial wizard keeps for a member, and what it keeps for a browser.

The suggestions a member dismissed are the member's (``member_preferences``),
so a suggestion dismissed on the laptop stays dismissed on the phone: the wizard
hub and the dashboard's "Needs attention" both leave them out. Whether the Setup
section is open is how one browser's page looks, and stays in that browser's
session storage under the key the NiceGUI page wrote.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nicegui import app

from kaleta.schemas.wizard_hub import MentorKey
from kaleta.services.member_preference_service import MemberPreferenceService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["DISMISSED_KEY", "WizardPreferenceStore", "WizardPreferences"]

#: The member preference, under the key NiceGUI's storage used (carried over at startup).
DISMISSED_KEY = "wizard_mentor_dismissed"
SETUP_OPEN_KEY = "wizard_onboarding_open"

_KNOWN: frozenset[str] = frozenset(key.value for key in MentorKey)


class WizardPreferences:
    """The suggestions one member dismissed."""

    def __init__(self, session: AsyncSession, user_id: int) -> None:
        self.user_id = user_id
        self._preferences = MemberPreferenceService(session)

    async def dismissed(self) -> frozenset[str]:
        """The dismissed suggestions' keys; a key this build does not know is left out."""
        stored = await self._preferences.get(self.user_id, DISMISSED_KEY)
        if not isinstance(stored, list):
            return frozenset()
        return frozenset(key for key in stored if isinstance(key, str) and key in _KNOWN)

    async def dismiss(self, key: MentorKey) -> None:
        await self._preferences.put(
            self.user_id, DISMISSED_KEY, sorted(await self.dismissed() | {key.value})
        )

    async def restore_all(self) -> None:
        """Bring every dismissed suggestion back, as Settings' reset does."""
        await self._preferences.put(self.user_id, DISMISSED_KEY, [])


class WizardPreferenceStore:
    """Whether this browser has the wizard's Setup section open (``app.storage.user``)."""

    @staticmethod
    def setup_open() -> bool | None:
        """Whether the member opened or closed the Setup section; ``None`` if never."""
        stored = app.storage.user.get(SETUP_OPEN_KEY)
        return stored if isinstance(stored, bool) else None

    @staticmethod
    def keep_setup_open(is_open: bool) -> None:
        app.storage.user[SETUP_OPEN_KEY] = is_open
