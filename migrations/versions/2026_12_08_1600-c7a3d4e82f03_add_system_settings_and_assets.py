"""Add system_settings and system_assets tables.

Revision ID: c7a3d4e82f03
Revises: b4f2c8e91d02
Create Date: 2026-12-08 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7a3d4e82f03"
down_revision: str | None = "b4f2c8e91d02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("is_secret", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("system_settings_pkey")),
    )
    op.create_index(op.f("system_settings_key_idx"), "system_settings", ["key"], unique=True)

    op.create_table(
        "system_assets",
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("etag", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("system_assets_pkey")),
    )
    op.create_index(op.f("system_assets_slug_idx"), "system_assets", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("system_assets_slug_idx"), table_name="system_assets")
    op.drop_table("system_assets")
    op.drop_index(op.f("system_settings_key_idx"), table_name="system_settings")
    op.drop_table("system_settings")
