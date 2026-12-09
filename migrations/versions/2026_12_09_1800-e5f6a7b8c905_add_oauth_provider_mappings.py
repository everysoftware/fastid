"""Add token_mapping and userinfo_mapping JSON columns to oauth_providers.

Revision ID: e5f6a7b8c905
Revises: d4e5f6a7b804
Create Date: 2026-12-09 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c905"
down_revision: str | None = "d4e5f6a7b804"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("oauth_providers", sa.Column("token_mapping", sa.JSON(), nullable=True))
    op.add_column("oauth_providers", sa.Column("userinfo_mapping", sa.JSON(), nullable=True))
    op.add_column("oauth_providers_version", sa.Column("token_mapping", sa.JSON(), autoincrement=False, nullable=True))
    op.add_column(
        "oauth_providers_version", sa.Column("userinfo_mapping", sa.JSON(), autoincrement=False, nullable=True)
    )


def downgrade() -> None:
    op.drop_column("oauth_providers_version", "userinfo_mapping")
    op.drop_column("oauth_providers_version", "token_mapping")
    op.drop_column("oauth_providers", "userinfo_mapping")
    op.drop_column("oauth_providers", "token_mapping")
