"""Добавить оформление приложений и историю изменений.

Revision ID: c714af92d603
Revises: bfa61bae871d
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c714af92d603"
down_revision: str | None = "bfa61bae871d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FIELDS = ("logo_url", "description", "homepage_url", "privacy_policy_url", "terms_of_service_url")


def upgrade() -> None:
    for table in ("apps", "apps_version"):
        for field in FIELDS:
            op.add_column(table, sa.Column(field, sa.String(), nullable=True))


def downgrade() -> None:
    for table in ("apps_version", "apps"):
        for field in reversed(FIELDS):
            op.drop_column(table, field)
