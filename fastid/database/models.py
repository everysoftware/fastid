# Import models for alembic
from sqlalchemy.orm import configure_mappers

from fastid.apps.models import App
from fastid.auth.models import (
    Permission,
    Role,
    RolePermission,
    User,
    UserPasskey,
    UserPermission,
    UserRecoveryCode,
    UserRole,
    UserTOTP,
)
from fastid.database.base import BaseOrm
from fastid.notify.models import EmailTemplate, Notification, TelegramTemplate
from fastid.oauth.models import OAuthAccount, OAuthProvider
from fastid.settings.models import SystemAsset, SystemSetting
from fastid.webhooks.models import Webhook, WebhookEvent

configure_mappers()


from fastid.database.versioning import (  # noqa: E402
    AppVersion,
    EmailTemplateVersion,
    OAuthAccountVersion,
    OAuthProviderVersion,
    TelegramTemplateVersion,
    Transaction,
    UserVersion,
    WebhookVersion,
)

__all__ = [
    "App",
    "BaseOrm",
    "OAuthAccount",
    "OAuthProvider",
    "User",
    "UserPasskey",
    "UserTOTP",
    "UserRecoveryCode",
    "Permission",
    "Role",
    "RolePermission",
    "UserRole",
    "UserPermission",
    "EmailTemplate",
    "TelegramTemplate",
    "Notification",
    "UserVersion",
    "AppVersion",
    "EmailTemplateVersion",
    "TelegramTemplateVersion",
    "Transaction",
    "WebhookVersion",
    "Webhook",
    "WebhookEvent",
    "OAuthAccountVersion",
    "OAuthProviderVersion",
    "SystemSetting",
    "SystemAsset",
]
