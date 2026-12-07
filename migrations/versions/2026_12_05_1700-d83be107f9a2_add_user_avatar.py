"""Добавить аватар пользователя в основную таблицу и историю."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d83be107f9a2"
down_revision: str | None = "c714af92d603"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("users", "users_version"):
        op.add_column(table, sa.Column("avatar_image", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    for table in ("users_version", "users"):
        op.drop_column(table, "avatar_image")
