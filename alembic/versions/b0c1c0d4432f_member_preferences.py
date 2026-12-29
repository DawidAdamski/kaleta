"""member_preferences: what one member keeps about how the app looks to them

One row per member and key with a JSON value: the dashboard's layout and the
mentor suggestions the member dismissed, which NiceGUI kept per browser in
``app.storage.user`` (plan ``spa-insight-wave-c``). The rows saved there are
carried over at startup, not here: a migration does not read the storage files.

No schema is hard-coded: a per-family run is rewritten by
``schema_translate_map`` in ``alembic/env.py`` (ADR-35/ADR-38).

Revision ID: b0c1c0d4432f
Revises: a7c2e9d41b38
Create Date: 2026-12-29 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "b0c1c0d4432f"
down_revision = "a7c2e9d41b38"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "member_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_member_preferences_user_id"),
            nullable=False,
        ),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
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
        sa.UniqueConstraint("user_id", "key", name="uq_member_preferences_user_key"),
    )


def downgrade() -> None:
    op.drop_table("member_preferences")
