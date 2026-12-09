"""Add RBAC roles, permissions, and assignment tables.

Revision ID: f6a7b8c9d006
Revises: e5f6a7b8c905
Create Date: 2026-12-09 19:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a7b8c9d006"
down_revision: str | None = "e5f6a7b8c905"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "permissions",
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("app_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["app_id"], ["apps.id"], name=op.f("permissions_app_id_fkey"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("permissions_pkey")),
        sa.UniqueConstraint("code", "app_id", name=op.f("permissions_code_key")),
    )
    op.create_index(op.f("permissions_app_id_idx"), "permissions", ["app_id"], unique=False)
    op.create_index(op.f("permissions_code_idx"), "permissions", ["code"], unique=False)

    op.create_table(
        "roles",
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("app_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["app_id"], ["apps.id"], name=op.f("roles_app_id_fkey"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("roles_pkey")),
        sa.UniqueConstraint("slug", "app_id", name=op.f("roles_slug_key")),
    )
    op.create_index(op.f("roles_app_id_idx"), "roles", ["app_id"], unique=False)
    op.create_index(op.f("roles_slug_idx"), "roles", ["slug"], unique=False)

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], name=op.f("role_permissions_permission_id_fkey"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("role_permissions_role_id_fkey"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("role_permissions_pkey")),
        sa.UniqueConstraint("role_id", "permission_id", name=op.f("role_permissions_role_id_key")),
    )
    op.create_index(op.f("role_permissions_permission_id_idx"), "role_permissions", ["permission_id"], unique=False)
    op.create_index(op.f("role_permissions_role_id_idx"), "role_permissions", ["role_id"], unique=False)

    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name=op.f("user_roles_role_id_fkey"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("user_roles_user_id_fkey"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("user_roles_pkey")),
        sa.UniqueConstraint("user_id", "role_id", name=op.f("user_roles_user_id_key")),
    )
    op.create_index(op.f("user_roles_role_id_idx"), "user_roles", ["role_id"], unique=False)
    op.create_index(op.f("user_roles_user_id_idx"), "user_roles", ["user_id"], unique=False)

    op.create_table(
        "user_permissions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], name=op.f("user_permissions_permission_id_fkey"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("user_permissions_user_id_fkey"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("user_permissions_pkey")),
        sa.UniqueConstraint("user_id", "permission_id", name=op.f("user_permissions_user_id_key")),
    )
    op.create_index(op.f("user_permissions_permission_id_idx"), "user_permissions", ["permission_id"], unique=False)
    op.create_index(op.f("user_permissions_user_id_idx"), "user_permissions", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("user_permissions_user_id_idx"), table_name="user_permissions")
    op.drop_index(op.f("user_permissions_permission_id_idx"), table_name="user_permissions")
    op.drop_table("user_permissions")

    op.drop_index(op.f("user_roles_user_id_idx"), table_name="user_roles")
    op.drop_index(op.f("user_roles_role_id_idx"), table_name="user_roles")
    op.drop_table("user_roles")

    op.drop_index(op.f("role_permissions_role_id_idx"), table_name="role_permissions")
    op.drop_index(op.f("role_permissions_permission_id_idx"), table_name="role_permissions")
    op.drop_table("role_permissions")

    op.drop_index(op.f("roles_slug_idx"), table_name="roles")
    op.drop_index(op.f("roles_app_id_idx"), table_name="roles")
    op.drop_table("roles")

    op.drop_index(op.f("permissions_code_idx"), table_name="permissions")
    op.drop_index(op.f("permissions_app_id_idx"), table_name="permissions")
    op.drop_table("permissions")
