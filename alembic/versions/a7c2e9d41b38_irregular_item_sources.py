"""irregular_items source links, irregular_suggestion_dismissals

``irregular_items.source_subscription_id`` / ``source_planned_id`` name the
payment schedule a fund item reserves money for (each linked to at most one
item: partial unique indexes); ``irregular_suggestion_dismissals`` holds the
schedules the user does not want suggested (plan ``irregular-fund-panel``,
Stage 2a). Schema only: no row is rewritten.

No schema is hard-coded: a per-family run is rewritten by
``schema_translate_map`` in ``alembic/env.py`` (ADR-35/ADR-38).

Revision ID: a7c2e9d41b38
Revises: f4460c3f7461
Create Date: 2026-12-16 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "a7c2e9d41b38"
down_revision = "f4460c3f7461"
branch_labels = None
depends_on = None

_KIND = sa.Enum(
    "SUBSCRIPTION",
    "PLANNED",
    name="irregularsourcekind",
    native_enum=False,
)


def upgrade() -> None:
    op.add_column(
        "irregular_items",
        sa.Column(
            "source_subscription_id",
            sa.Integer(),
            sa.ForeignKey(
                "subscriptions.id",
                ondelete="SET NULL",
                name="fk_irregular_items_source_subscription_id",
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "irregular_items",
        sa.Column(
            "source_planned_id",
            sa.Integer(),
            sa.ForeignKey(
                "planned_transactions.id",
                ondelete="SET NULL",
                name="fk_irregular_items_source_planned_id",
            ),
            nullable=True,
        ),
    )
    op.create_index(
        "uq_irregular_items_source_subscription_id",
        "irregular_items",
        ["source_subscription_id"],
        unique=True,
        postgresql_where=sa.text("source_subscription_id IS NOT NULL"),
    )
    op.create_index(
        "uq_irregular_items_source_planned_id",
        "irregular_items",
        ["source_planned_id"],
        unique=True,
        postgresql_where=sa.text("source_planned_id IS NOT NULL"),
    )
    op.create_table(
        "irregular_suggestion_dismissals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_kind", _KIND, nullable=False),
        sa.Column("source_key", sa.String(64), nullable=False),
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
            "source_kind", "source_key", name="uq_irregular_suggestion_dismissals_source"
        ),
    )


def downgrade() -> None:
    op.drop_table("irregular_suggestion_dismissals")
    op.drop_index("uq_irregular_items_source_planned_id", table_name="irregular_items")
    op.drop_index("uq_irregular_items_source_subscription_id", table_name="irregular_items")
    op.drop_column("irregular_items", "source_planned_id")
    op.drop_column("irregular_items", "source_subscription_id")
