"""investment holdings, purchases and valuations

``holdings`` are the instruments a family owns (ETF, stock, bond, fund);
``holding_purchases`` are the lots bought, each optionally linked to the
ledger row that paid for it (one row pays for at most one purchase);
``holding_valuations`` are the unit prices the user entered, one per holding
and day (plan ``investment-tracking``, ADR-40).

No schema is hard-coded: a per-family run is rewritten by
``schema_translate_map`` in ``alembic/env.py`` (ADR-35/ADR-38).

Revision ID: 0ab8cc4436ca
Revises: e7a3c5b19d42
Create Date: 2026-12-10 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0ab8cc4436ca"
down_revision = "e7a3c5b19d42"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "holdings",
        sa.Column("id", sa.Integer(), primary_key=True),
        # ``EncryptedText``: ciphertext, like other user text.
        sa.Column("name", sa.LargeBinary(), nullable=False),
        sa.Column("symbol", sa.LargeBinary(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "ETF",
                "STOCK",
                "BOND",
                "FUND",
                "OTHER",
                name="instrumentkind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("note", sa.LargeBinary(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        *_timestamps(),
    )

    op.create_table(
        "holding_purchases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "holding_id",
            sa.Integer(),
            sa.ForeignKey("holdings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("purchased_on", sa.Date(), nullable=False),
        sa.Column("units", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column(
            "transaction_id",
            sa.Integer(),
            sa.ForeignKey("transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint("transaction_id", name="holding_purchases_transaction_id_key"),
    )
    op.create_index("ix_holding_purchases_holding_id", "holding_purchases", ["holding_id"])

    op.create_table(
        "holding_valuations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "holding_id",
            sa.Integer(),
            sa.ForeignKey("holdings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("valued_on", sa.Date(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=6), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("holding_id", "valued_on", name="uq_holding_valuations_day"),
    )
    op.create_index("ix_holding_valuations_holding_id", "holding_valuations", ["holding_id"])


def downgrade() -> None:
    op.drop_index("ix_holding_valuations_holding_id", table_name="holding_valuations")
    op.drop_table("holding_valuations")
    op.drop_index("ix_holding_purchases_holding_id", table_name="holding_purchases")
    op.drop_table("holding_purchases")
    op.drop_table("holdings")
