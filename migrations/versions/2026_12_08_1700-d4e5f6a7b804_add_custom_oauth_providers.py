"""Add custom OAuth2/OIDC fields to oauth_providers.

Revision ID: d4e5f6a7b804
Revises: c7a3d4e82f03
Create Date: 2026-12-08 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4e5f6a7b804"
down_revision: str | None = "c7a3d4e82f03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STR_FIELDS = (
    "display_name",
    "issuer_url",
    "authorization_url",
    "token_url",
    "userinfo_url",
    "jwks_uri",
    "scopes",
    "icon_url",
    "button_color",
)


def upgrade() -> None:
    op.add_column(
        "oauth_providers", sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )
    op.add_column(
        "oauth_providers", sa.Column("use_pkce", sa.Boolean(), nullable=False, server_default=sa.text("true"))
    )
    for field in STR_FIELDS:
        op.add_column("oauth_providers", sa.Column(field, sa.String(), nullable=True))

    op.add_column("oauth_providers_version", sa.Column("is_custom", sa.Boolean(), autoincrement=False, nullable=True))
    op.add_column("oauth_providers_version", sa.Column("use_pkce", sa.Boolean(), autoincrement=False, nullable=True))
    for field in STR_FIELDS:
        op.add_column("oauth_providers_version", sa.Column(field, sa.String(), autoincrement=False, nullable=True))


def downgrade() -> None:
    for field in reversed(STR_FIELDS):
        op.drop_column("oauth_providers_version", field)
    op.drop_column("oauth_providers_version", "use_pkce")
    op.drop_column("oauth_providers_version", "is_custom")

    for field in reversed(STR_FIELDS):
        op.drop_column("oauth_providers", field)
    op.drop_column("oauth_providers", "use_pkce")
    op.drop_column("oauth_providers", "is_custom")
