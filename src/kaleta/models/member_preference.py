# SPDX-License-Identifier: AGPL-3.0-or-later
"""What one member keeps about how the app looks to them, by key."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kaleta.db.base import Base
from kaleta.models.mixins import TimestampMixin


class MemberPreference(TimestampMixin, Base):
    """One preference of one member: the dashboard's layout, the dismissed suggestions.

    It lives in the family's schema, keyed by the member's row in the family's own
    ``users`` table, so a family's export and its deletion take it along, and a
    member who leaves takes theirs (``ondelete`` cascade). It used to be NiceGUI's
    ``app.storage.user``, which belonged to one browser and was lost with it.
    """

    __tablename__ = "member_preferences"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_member_preferences_user_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)

    def __repr__(self) -> str:
        return f"<MemberPreference user_id={self.user_id} key={self.key!r}>"
