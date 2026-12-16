# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Integer, Numeric, text
from sqlalchemy.orm import Mapped, mapped_column

from kaleta.db.base import Base
from kaleta.db.types import EncryptedText
from kaleta.models.mixins import TimestampMixin, UserOwnedMixin


class IrregularItem(TimestampMixin, UserOwnedMixin, Base):
    """One yearly cost an irregular-expenses fund saves for (car insurance, property tax).

    ``due_month`` (1–12) is when it is usually paid; ``None`` for a cost
    without a month. ``category_id`` is what a payment of it is booked under.

    ``source_subscription_id`` / ``source_planned_id`` name the payment
    schedule the item reserves money for, when it came from a suggestion or
    was linked to one: the schedule stays the source, the item only sets the
    money aside. A source is linked to at most one item (partial unique
    indexes); deleting the source leaves the item, unlinked.
    """

    __tablename__ = "irregular_items"
    __table_args__ = (
        Index(
            "uq_irregular_items_source_subscription_id",
            "source_subscription_id",
            unique=True,
            postgresql_where=text("source_subscription_id IS NOT NULL"),
        ),
        Index(
            "uq_irregular_items_source_planned_id",
            "source_planned_id",
            unique=True,
            postgresql_where=text("source_planned_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fund_id: Mapped[int] = mapped_column(
        ForeignKey("reserve_funds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(EncryptedText("irregular_items.name"), nullable=False)
    yearly_amount: Mapped[Decimal] = mapped_column(Numeric(precision=15, scale=2), nullable=False)
    due_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    source_subscription_id: Mapped[int | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    source_planned_id: Mapped[int | None] = mapped_column(
        ForeignKey("planned_transactions.id", ondelete="SET NULL"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<IrregularItem id={self.id} fund_id={self.fund_id}>"
