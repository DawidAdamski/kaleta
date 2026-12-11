# SPDX-License-Identifier: AGPL-3.0-or-later
"""Investment holdings: what was bought, at what cost, and what it is worth now.

A holding is an instrument the family owns (an ETF, a stock, a bond). Its
units and cost basis come from its purchases; its value is the units held
times the latest price the user entered (ADR-40). Prices are entered by hand —
there is no market-data feed.
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, UniqueConstraint, exists
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from kaleta.db.base import Base
from kaleta.db.types import EncryptedText
from kaleta.models.mixins import TimestampMixin, UserOwnedMixin
from kaleta.models.transaction import Transaction


class InstrumentKind(enum.StrEnum):
    ETF = "etf"
    STOCK = "stock"
    BOND = "bond"
    FUND = "fund"
    OTHER = "other"


class Holding(TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "holdings"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(EncryptedText("holdings.name"), nullable=False)
    symbol: Mapped[str | None] = mapped_column(EncryptedText("holdings.symbol"), nullable=True)
    kind: Mapped[InstrumentKind] = mapped_column(
        SAEnum(InstrumentKind, native_enum=False), nullable=False, default=InstrumentKind.OTHER
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="PLN")
    note: Mapped[str] = mapped_column(EncryptedText("holdings.note"), nullable=False, default="")
    #: "I no longer hold this": kept for its history, left out of net worth.
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    purchases: Mapped[list[HoldingPurchase]] = relationship(
        back_populates="holding",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="HoldingPurchase.purchased_on",
    )
    valuations: Mapped[list[HoldingValuation]] = relationship(
        back_populates="holding",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="HoldingValuation.valued_on",
    )

    def __repr__(self) -> str:
        return f"<Holding id={self.id} kind={self.kind} currency={self.currency}>"


class HoldingPurchase(TimestampMixin, Base):
    """One lot: units bought on a day at a unit price.

    ``transaction_id`` is the contribution link (KAL-INV-004): the ledger row
    the money for this purchase left on. A row pays for at most one purchase.
    """

    __tablename__ = "holding_purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    holding_id: Mapped[int] = mapped_column(
        ForeignKey("holdings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    purchased_on: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    units: Mapped[Decimal] = mapped_column(Numeric(precision=20, scale=8), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=6), nullable=False)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, unique=True
    )

    holding: Mapped[Holding] = relationship(back_populates="purchases")


class HoldingValuation(TimestampMixin, Base):
    """The price of one unit on a day, as the user entered it."""

    __tablename__ = "holding_valuations"
    __table_args__ = (
        UniqueConstraint("holding_id", "valued_on", name="uq_holding_valuations_day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    holding_id: Mapped[int] = mapped_column(
        ForeignKey("holdings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    valued_on: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=6), nullable=False)

    holding: Mapped[Holding] = relationship(back_populates="valuations")


# "This row paid for a purchase" (KAL-INV-004), readable on every loaded
# transaction — the ledger's chip and the API's ``investment_contribution`` —
# without a column of its own: the link lives on the purchase. Attached here,
# not in ``transaction.py``, because that module must not import this one.
Transaction.investment_contribution = column_property(  # type: ignore[assignment]
    exists().where(HoldingPurchase.transaction_id == Transaction.id)
)
