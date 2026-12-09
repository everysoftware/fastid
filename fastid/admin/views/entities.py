from typing import Any
from urllib.parse import urlencode

import anyio.to_thread
from sqladmin import action
from sqladmin.authentication import login_required
from sqladmin.filters import AllUniqueStringValuesFilter, BooleanFilter, OperationColumnFilter
from sqlalchemy import delete, select
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from wtforms import Form, PasswordField
from wtforms.validators import Optional as OptionalValidator

from fastid.admin.views.base import BaseView
from fastid.database.models import (
    Notification,
    OAuthAccount,
    Permission,
    Role,
    User,
    UserPasskey,
    UserRecoveryCode,
    UserTOTP,
)
from fastid.security.crypto import crypt_ctx


class UserAdmin(BaseView, model=User):
    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-users"
    category = "Entities"
    category_icon = "fa-solid fa-cloud"

    form_excluded_columns = [
        "versions",
        "avatar_image",
        "hashed_password",
        "oauth_accounts",
        "notifications",
        "totp",
        "recovery_codes",
        "passkeys",
        "created_at",
        "updated_at",
    ]
    column_details_exclude_list = [
        "versions",
        "avatar_image",
        "hashed_password",
        "totp",
        "recovery_codes",
        "passkeys",
    ]

    column_list = [
        User.id,
        User.email,
        User.first_name,
        User.last_name,
        User.is_active,
        User.is_superuser,
        User.is_verified,
        User.created_at,
        User.updated_at,
    ]

    column_filters = [
        BooleanFilter(User.is_active),
        BooleanFilter(User.is_verified),
        BooleanFilter(User.is_superuser),
        OperationColumnFilter(User.email),
        OperationColumnFilter(User.first_name),
        OperationColumnFilter(User.last_name),
    ]

    column_labels = {
        User.first_name: "First Name",
        User.last_name: "Last Name",
        User.email: "Email",
        User.telegram_id: "Telegram ID",
        User.is_active: "Active",
        User.is_verified: "Verified",
        User.is_superuser: "Superuser",
        User.created_at: "Created",
        User.updated_at: "Updated",
    }

    async def scaffold_form(self, rules: list[str] | None = None) -> type[Form]:
        base_form = await super().scaffold_form(rules)
        return type(
            "UserAdminForm",
            (base_form,),
            {
                "password": PasswordField(
                    "Password",
                    validators=[OptionalValidator()],
                    description=(
                        "Plaintext password - hashed automatically with FastID's password hasher. "
                        "Leave blank when editing to keep the existing password."
                    ),
                    render_kw={
                        "class": "form-control",
                        "autocomplete": "new-password",
                        "placeholder": "Enter new password (optional on edit)",
                    },
                ),
            },
        )

    async def on_model_change(
        self,
        data: dict[str, Any],
        model: User,
        is_created: bool,  # noqa: FBT001 - SQLAdmin callback signature
        request: Request,  # noqa: ARG002 - SQLAdmin callback signature
    ) -> None:
        raw_password = data.pop("password", None)
        if isinstance(raw_password, str) and raw_password:
            model.hashed_password = await anyio.to_thread.run_sync(crypt_ctx.hash, raw_password)

        raw_email = data.get("email")
        if isinstance(raw_email, str):
            email = raw_email.strip()
            data["email"] = email or None
            if email:
                async with self.session_maker() as session:
                    stmt = select(User.id).where(User.email == email)
                    if not is_created and model.id is not None:
                        stmt = stmt.where(User.id != model.id)
                    existing = (await session.execute(stmt)).scalar_one_or_none()
                    if existing is not None:
                        msg = f"A user with email '{email}' already exists."
                        raise ValueError(msg)

    @action(
        name="generate_token",
        label="Generate Token",
        add_in_detail=True,
        add_in_list=True,
    )
    @login_required
    async def action_generate_token(self, request: Request) -> Response:
        pks = request.query_params.get("pks", "")
        pk = pks.split(",")[0].strip() if pks else ""
        query = urlencode({"tab": "token", **({"user_id": pk} if pk else {})})
        url = str(request.url_for("admin:view-user_tools"))
        return RedirectResponse(f"{url}?{query}", status_code=302)

    @action(
        name="impersonate",
        label="Impersonate",
        add_in_detail=True,
        add_in_list=True,
    )
    @login_required
    async def action_impersonate(self, request: Request) -> Response:
        pks = request.query_params.get("pks", "")
        pk = pks.split(",")[0].strip() if pks else ""
        query = urlencode({"tab": "impersonate", **({"user_id": pk} if pk else {})})
        url = str(request.url_for("admin:view-user_tools"))
        return RedirectResponse(f"{url}?{query}", status_code=302)

    @action(
        name="reset_totp",
        label="Reset 2FA",
        confirmation_message="Reset two-factor authentication and recovery codes for the selected user(s)?",
        add_in_detail=True,
        add_in_list=True,
    )
    @login_required
    async def action_reset_totp(self, request: Request) -> Response:
        pks = [pk.strip() for pk in request.query_params.get("pks", "").split(",") if pk.strip()]
        if pks:
            async with self.session_maker() as session:
                await session.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id.in_(pks)))
                await session.execute(delete(UserTOTP).where(UserTOTP.user_id.in_(pks)))
                await session.commit()
        referer = request.headers.get("Referer") or str(request.url_for("admin:list", identity="user"))
        return RedirectResponse(referer, status_code=302)

    @action(
        name="reset_passkeys",
        label="Reset Passkeys",
        confirmation_message="Remove all registered passkeys for the selected user(s)?",
        add_in_detail=True,
        add_in_list=True,
    )
    @login_required
    async def action_reset_passkeys(self, request: Request) -> Response:
        pks = [pk.strip() for pk in request.query_params.get("pks", "").split(",") if pk.strip()]
        if pks:
            async with self.session_maker() as session:
                await session.execute(delete(UserPasskey).where(UserPasskey.user_id.in_(pks)))
                await session.commit()
        referer = request.headers.get("Referer") or str(request.url_for("admin:list", identity="user"))
        return RedirectResponse(referer, status_code=302)


class OAuthAccountAdmin(BaseView, model=OAuthAccount):
    name = "OAuth Account"
    name_plural = "OAuth Accounts"
    icon = "fa-brands fa-google"
    category = "Entities"

    column_list = [
        OAuthAccount.id,
        OAuthAccount.user,
        OAuthAccount.provider,
        OAuthAccount.email,
        OAuthAccount.display_name,
        OAuthAccount.created_at,
        OAuthAccount.updated_at,
    ]
    column_filters = [
        AllUniqueStringValuesFilter(OAuthAccount.provider),
        OperationColumnFilter(OAuthAccount.user_id),
        OperationColumnFilter(OAuthAccount.email),
    ]


class NotificationAdmin(BaseView, model=Notification):
    name = "Notification"
    name_plural = "Notifications"
    icon = "fa-solid fa-bell"
    category = "Entities"

    column_list = [
        Notification.id,
        Notification.user,
        Notification.type,
        Notification.template,
        Notification.created_at,
        Notification.updated_at,
    ]
    column_filters = [
        AllUniqueStringValuesFilter(Notification.type),
        OperationColumnFilter(Notification.user_id),
        OperationColumnFilter(Notification.template),
    ]


class RoleAdmin(BaseView, model=Role):
    name = "Role"
    name_plural = "Roles"
    icon = "fa-solid fa-user-shield"
    category = "Entities"

    column_list = [Role.id, Role.slug, Role.name, Role.app_id, Role.created_at]
    column_filters = [OperationColumnFilter(Role.slug), OperationColumnFilter(Role.app_id)]
    column_labels = {
        Role.slug: "Slug",
        Role.name: "Name",
        Role.description: "Description",
        Role.app_id: "App ID",
        Role.created_at: "Created",
        Role.updated_at: "Updated",
    }


class PermissionAdmin(BaseView, model=Permission):
    name = "Permission"
    name_plural = "Permissions"
    icon = "fa-solid fa-key"
    category = "Entities"

    column_list = [Permission.id, Permission.code, Permission.name, Permission.app_id, Permission.created_at]
    column_filters = [OperationColumnFilter(Permission.code), OperationColumnFilter(Permission.app_id)]
    column_labels = {
        Permission.code: "Code",
        Permission.name: "Name",
        Permission.description: "Description",
        Permission.app_id: "App ID",
        Permission.created_at: "Created",
        Permission.updated_at: "Updated",
    }
