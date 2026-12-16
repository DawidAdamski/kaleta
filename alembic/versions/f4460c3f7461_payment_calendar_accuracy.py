"""subscriptions.last_seen_at, transactions.planned_occurrence_date, planned_occurrence_skips

``subscriptions.last_seen_at`` is the last charge matched to a subscription;
``transactions.planned_occurrence_date`` is the planned occurrence a row settles
when it is not the row's own date; ``planned_occurrence_skips`` are occurrences
the user said will not be posted (plan ``payment-calendar-accuracy``).

No schema is hard-coded: a per-family run is rewritten by
``schema_translate_map`` in ``alembic/env.py`` (ADR-35/ADR-38).

Revision ID: f4460c3f7461
Revises: 6f5e8d9a660c
Create Date: 2026-12-16 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "f4460c3f7461"
down_revision = "6f5e8d9a660c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("last_seen_at", sa.Date(), nullable=True))
    op.add_column("transactions", sa.Column("planned_occurrence_date", sa.Date(), nullable=True))
    op.create_table(
        "planned_occurrence_skips",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "planned_transaction_id",
            sa.Integer(),
            sa.ForeignKey("planned_transactions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("occurrence_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "planned_transaction_id",
            "occurrence_date",
            name="uq_planned_occurrence_skips_occurrence",
        ),
    )


def downgrade() -> None:
    op.drop_table("planned_occurrence_skips")
    op.drop_column("transactions", "planned_occurrence_date")
    op.drop_column("subscriptions", "last_seen_at")
