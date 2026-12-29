# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read and write one member's preferences, one JSON value per key."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from kaleta.models.member_preference import MemberPreference

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["MemberPreferenceService"]


class MemberPreferenceService:
    """``member_preferences`` of the family the session is in."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int, key: str) -> Any:
        """The stored value, or ``None`` when the member has none."""
        return await self.session.scalar(
            select(MemberPreference.value).where(
                MemberPreference.user_id == user_id, MemberPreference.key == key
            )
        )

    async def put(self, user_id: int, key: str, value: Any) -> None:
        """Keep ``value``, over what was there. One statement: two tabs saving race safely."""
        statement = pg_insert(MemberPreference).values(user_id=user_id, key=key, value=value)
        await self.session.execute(
            statement.on_conflict_do_update(
                constraint="uq_member_preferences_user_key",
                set_={"value": statement.excluded.value, "updated_at": func.now()},
            )
        )
        await self.session.commit()

    async def put_if_absent(self, user_id: int, key: str, value: Any) -> bool:
        """Keep ``value`` unless the member has the key already; ``True`` when it was kept.

        Not committed: the caller writes several and commits once.
        """
        statement = (
            pg_insert(MemberPreference)
            .values(user_id=user_id, key=key, value=value)
            .on_conflict_do_nothing(constraint="uq_member_preferences_user_key")
            .returning(MemberPreference.id)
        )
        return (await self.session.scalar(statement)) is not None
