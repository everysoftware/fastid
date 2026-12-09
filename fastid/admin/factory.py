from pathlib import Path
from typing import Any

from fastapi import FastAPI
from sqladmin import Admin, ModelView
from sqladmin import BaseView as SQLAdminBaseView
from sqladmin.authentication import login_required
from sqlalchemy import Engine, func, select
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.requests import Request
from starlette.responses import Response

from fastid.admin.auth import admin_auth
from fastid.admin.utils import resolve_current_browser_user
from fastid.admin.views.app_tools import AppToolsView
from fastid.admin.views.entities import (
    NotificationAdmin,
    OAuthAccountAdmin,
    PermissionAdmin,
    RoleAdmin,
    UserAdmin,
)
from fastid.admin.views.oauth_providers import OAuthProvidersView
from fastid.admin.views.settings import (
    AppAdmin,
    EmailTemplateAdmin,
    TelegramTemplateAdmin,
    WebhookAdmin,
    WebhookEventAdmin,
)
from fastid.admin.views.system_settings import SystemSettingsView
from fastid.admin.views.template_editor import TemplateEditorView
from fastid.admin.views.tools import UserToolsView
from fastid.admin.views.versioning import (
    AppVersionAdmin,
    EmailTemplateVersionAdmin,
    OAuthAccountVersionAdmin,
    OAuthProviderVersionAdmin,
    TelegramTemplateVersionAdmin,
    TransactionAdmin,
    UserVersionAdmin,
    WebhookVersionAdmin,
)
from fastid.core.assets import get_assets_version
from fastid.core.base import AppFactory
from fastid.core.i18n import LocaleMiddleware, get_locale, js_catalog, translate
from fastid.database.models import App, OAuthAccount, OAuthProvider, User, Webhook
from fastid.settings.utils import runtime_settings

TEMPLATES_DIR = str(Path(__file__).resolve().parents[2] / "templates")


class FastIDAdmin(Admin):
    def add_base_view(self, view: type[SQLAdminBaseView]) -> None:
        view._admin_ref = self  # noqa: SLF001 - SQLAdmin declares _admin_ref on BaseView but omits setting it
        super().add_base_view(view)

    def add_model_view(self, view: type[ModelView]) -> None:
        view._admin_ref = self  # noqa: SLF001 - Ensure @login_required on custom ModelView actions resolves auth backend
        super().add_model_view(view)

    @login_required
    async def index(self, request: Request) -> Response:
        async with self.session_maker() as session:
            total_users = (await session.execute(select(func.count(User.id)))).scalar_one()
            active_users = (
                await session.execute(select(func.count(User.id)).where(User.is_active.is_(True)))
            ).scalar_one()
            verified_users = (
                await session.execute(select(func.count(User.id)).where(User.is_verified.is_(True)))
            ).scalar_one()
            superusers = (
                await session.execute(select(func.count(User.id)).where(User.is_superuser.is_(True)))
            ).scalar_one()
            total_apps = (await session.execute(select(func.count(App.id)))).scalar_one()
            active_apps = (
                await session.execute(select(func.count(App.id)).where(App.is_active.is_(True)))
            ).scalar_one()
            total_providers = (await session.execute(select(func.count(OAuthProvider.id)))).scalar_one()
            enabled_providers = (
                await session.execute(select(func.count(OAuthProvider.id)).where(OAuthProvider.enabled.is_(True)))
            ).scalar_one()
            total_webhooks = (await session.execute(select(func.count(Webhook.id)))).scalar_one()
            total_oauth_accounts = (await session.execute(select(func.count(OAuthAccount.id)))).scalar_one()
            recent_users_res = await session.execute(select(User).order_by(User.created_at.desc()).limit(6))
            recent_users = list(recent_users_res.scalars().all())

        browser_user = await resolve_current_browser_user(request, self.session_maker)
        return await self.templates.TemplateResponse(
            request,
            "sqladmin/index.html",
            {
                "title": "Overview",
                "subtitle": "FastID Identity & Access Management",
                "stats": {
                    "total_users": total_users,
                    "active_users": active_users,
                    "verified_users": verified_users,
                    "superusers": superusers,
                    "total_apps": total_apps,
                    "active_apps": active_apps,
                    "total_providers": total_providers,
                    "enabled_providers": enabled_providers,
                    "total_webhooks": total_webhooks,
                    "total_oauth_accounts": total_oauth_accounts,
                },
                "recent_users": recent_users,
                "browser_user": browser_user,
            },
        )


class AdminAppFactory(AppFactory):
    name = "admin"

    def __init__(
        self,
        engine: Engine | AsyncEngine,
        **admin_kwargs: Any,
    ) -> None:
        self.engine = engine
        self.admin_kwargs = admin_kwargs

    def create(self) -> FastAPI:
        app = FastAPI()
        kwargs = {"templates_dir": TEMPLATES_DIR, **self.admin_kwargs}
        admin = FastIDAdmin(
            app,
            self.engine,
            authentication_backend=admin_auth,
            **kwargs,
        )
        app.add_middleware(LocaleMiddleware)
        admin.templates.env.globals["_"] = translate
        admin.templates.env.globals["get_locale"] = get_locale
        admin.templates.env.globals["js_catalog"] = js_catalog
        admin.templates.env.globals["asset_v"] = get_assets_version()
        admin.templates.env.globals["get_appearance"] = runtime_settings.get_appearance_context
        admin.templates.env.globals["get_branding_title"] = runtime_settings.get_branding_title
        # Users & Tools
        admin.add_view(UserAdmin)
        admin.add_view(RoleAdmin)
        admin.add_view(PermissionAdmin)
        admin.add_base_view(UserToolsView)
        admin.add_view(OAuthAccountAdmin)
        admin.add_view(NotificationAdmin)
        # Settings
        admin.add_base_view(SystemSettingsView)
        admin.add_view(AppAdmin)
        admin.add_base_view(AppToolsView)
        admin.add_base_view(OAuthProvidersView)
        admin.add_view(WebhookAdmin)
        admin.add_view(WebhookEventAdmin)
        admin.add_view(EmailTemplateAdmin)
        admin.add_view(TelegramTemplateAdmin)
        admin.add_base_view(TemplateEditorView)
        # Versioning
        admin.add_view(TransactionAdmin)
        admin.add_view(UserVersionAdmin)
        admin.add_view(OAuthAccountVersionAdmin)
        admin.add_view(AppVersionAdmin)
        admin.add_view(OAuthProviderVersionAdmin)
        admin.add_view(WebhookVersionAdmin)
        admin.add_view(EmailTemplateVersionAdmin)
        admin.add_view(TelegramTemplateVersionAdmin)
        return app
