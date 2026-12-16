# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime

from sqlalchemy import Date, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kaleta.db.base import Base
from kaleta.models.mixins import TimestampMixin


class PlannedOccurrenceSkip(TimestampMixin, Base):
    """One occurrence of a planned transaction that will not be posted.

    The payment did not happen, or happened outside the tracked accounts (in
    cash, as a one-off change of a standing order). A skipped occurrence counts
    as settled: it leaves the overdue list and the Payment Calendar, and no
    transaction is created for it. Deleting the row undoes the skip.
    """

    __tablename__ = "planned_occurrence_skips"
    __table_args__ = (
        UniqueConstraint(
            "planned_transaction_id",
            "occurrence_date",
            name="uq_planned_occurrence_skips_occurrence",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    planned_transaction_id: Mapped[int] = mapped_column(
        ForeignKey("planned_transactions.id", ondelete="CASCADE"), nullable=False
    )
    occurrence_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
