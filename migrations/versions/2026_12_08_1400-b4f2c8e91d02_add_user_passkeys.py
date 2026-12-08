"""Add user passkeys table.

Revision ID: b4f2c8e91d02
Revises: a91e4f2b7c01
Create Date: 2026-12-08 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4f2c8e91d02"
down_revision: str | None = "a91e4f2b7c01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_passkeys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.String(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("transports", sa.String(), nullable=True),
        sa.Column("aaguid", sa.String(), nullable=True),
        sa.Column("backup_eligible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("backup_state", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("user_passkeys_user_id_fkey"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("user_passkeys_pkey")),
    )
    op.create_index(op.f("user_passkeys_user_id_idx"), "user_passkeys", ["user_id"], unique=False)
    op.create_index(op.f("user_passkeys_credential_id_idx"), "user_passkeys", ["credential_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("user_passkeys_credential_id_idx"), table_name="user_passkeys")
    op.drop_index(op.f("user_passkeys_user_id_idx"), table_name="user_passkeys")
    op.drop_table("user_passkeys")
