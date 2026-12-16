# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import enum

from sqlalchemy import Enum as SAEnum
from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kaleta.db.base import Base
from kaleta.models.mixins import TimestampMixin


class IrregularSourceKind(enum.StrEnum):
    """Where a suggested irregular-fund item comes from."""

    SUBSCRIPTION = "subscription"
    PLANNED = "planned"


class IrregularSuggestionDismissal(TimestampMixin, Base):
    """A payment schedule the user does not want suggested as a fund item.

    Keyed by source only, with no amount: a price rise does not bring the
    suggestion back. It holds for every irregular fund. ``source_key`` is the
    source's id as text.
    """

    __tablename__ = "irregular_suggestion_dismissals"
    __table_args__ = (
        UniqueConstraint(
            "source_kind", "source_key", name="uq_irregular_suggestion_dismissals_source"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_kind: Mapped[IrregularSourceKind] = mapped_column(
        SAEnum(IrregularSourceKind, native_enum=False), nullable=False
    )
    source_key: Mapped[str] = mapped_column(String(64), nullable=False)
