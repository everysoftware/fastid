from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

from sqladmin import BaseView as SQLAdminBaseView
from sqladmin import expose
from sqladmin.authentication import login_required
from starlette import status

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
    from starlette.datastructures import FormData
    from starlette.requests import Request
    from starlette.responses import Response

from fastid.admin.views.tools import get_admin_csrf, is_valid_csrf
from fastid.auth.server import get_server_url
from fastid.core.config import core_settings
from fastid.core.i18n import translate
from fastid.core.urls import join_url_path
from fastid.database.uow import SQLAlchemyUOW
from fastid.oauth.constants import (
    BUILTIN_PROVIDER_SPECS,
    DEFAULT_CUSTOM_BUTTON_COLOR,
    DEFAULT_CUSTOM_SCOPES,
    OAUTH_PROVIDER_NAMES,
)
from fastid.oauth.exceptions import (
    OAuthProviderAlreadyExistsError,
    OAuthProviderNotFoundError,
    OAuthProviderValidationError,
)
from fastid.oauth.provider_service import OAuthProviderService
from fastid.oauth.schemas import BuiltinOAuthProviderUpdate, CustomOAuthProviderPayload, OAuthProviderDTO
from fastid.oauth.utils import parse_mapping_json


def _format_mapping_json(mapping: dict[str, str] | None) -> str:
    if not mapping:
        return ""
    return json.dumps(mapping, indent=2)


def _default_custom_form() -> dict[str, Any]:
    return {
        "name": "",
        "display_name": "",
        "client_id": "",
        "client_secret": "",
        "issuer_url": "",
        "authorization_url": "",
        "token_url": "",
        "userinfo_url": "",
        "jwks_uri": "",
        "scopes": DEFAULT_CUSTOM_SCOPES,
        "use_pkce": True,
        "icon_url": "",
        "button_color": DEFAULT_CUSTOM_BUTTON_COLOR,
        "token_mapping_json": "",
        "userinfo_mapping_json": "",
        "enabled": True,
    }


def _form_from_provider(provider: OAuthProviderDTO) -> dict[str, Any]:
    return {
        "name": provider.name,
        "display_name": provider.display_name or provider.name,
        "client_id": provider.client_id,
        "client_secret": "",
        "issuer_url": provider.issuer_url or "",
        "authorization_url": provider.authorization_url or "",
        "token_url": provider.token_url or "",
        "userinfo_url": provider.userinfo_url or "",
        "jwks_uri": provider.jwks_uri or "",
        "scopes": provider.scopes or DEFAULT_CUSTOM_SCOPES,
        "use_pkce": provider.use_pkce,
        "icon_url": provider.icon_url or "",
        "button_color": provider.button_color or DEFAULT_CUSTOM_BUTTON_COLOR,
        "token_mapping_json": _format_mapping_json(provider.token_mapping),
        "userinfo_mapping_json": _format_mapping_json(provider.userinfo_mapping),
        "enabled": provider.enabled,
    }


def _extract_custom_form(form: FormData) -> dict[str, Any]:
    return {
        "name": str(form.get("name") or "").strip(),
        "display_name": str(form.get("display_name") or "").strip(),
        "client_id": str(form.get("client_id") or "").strip(),
        "client_secret": str(form.get("client_secret") or ""),
        "issuer_url": str(form.get("issuer_url") or "").strip(),
        "authorization_url": str(form.get("authorization_url") or "").strip(),
        "token_url": str(form.get("token_url") or "").strip(),
        "userinfo_url": str(form.get("userinfo_url") or "").strip(),
        "jwks_uri": str(form.get("jwks_uri") or "").strip(),
        "scopes": str(form.get("scopes") or "").strip() or DEFAULT_CUSTOM_SCOPES,
        "use_pkce": form.get("use_pkce") in {"1", "on", "true"},
        "icon_url": str(form.get("icon_url") or "").strip(),
        "button_color": str(form.get("button_color") or "").strip() or DEFAULT_CUSTOM_BUTTON_COLOR,
        "token_mapping_json": str(form.get("token_mapping_json") or "").strip(),
        "userinfo_mapping_json": str(form.get("userinfo_mapping_json") or "").strip(),
        "enabled": form.get("enabled") in {"1", "on", "true"},
    }


def _build_custom_payload(values: dict[str, Any]) -> CustomOAuthProviderPayload:
    payload_data = {k: v for k, v in values.items() if k not in {"token_mapping_json", "userinfo_mapping_json"}}
    payload_data["token_mapping"] = parse_mapping_json(
        values.get("token_mapping_json"), field_label="Token mapping JSON"
    )
    payload_data["userinfo_mapping"] = parse_mapping_json(
        values.get("userinfo_mapping_json"), field_label="Userinfo mapping JSON"
    )
    return CustomOAuthProviderPayload(**payload_data)


def _status_meta(provider: OAuthProviderDTO) -> tuple[str, str]:
    if provider.enabled and provider.client_id.strip():
        return "Active", "is-active"
    if provider.enabled:
        return "Enabled (Missing ID)", "is-warning"
    if provider.client_id.strip():
        return "Configured (Disabled)", "is-configured"
    return "Not configured", "is-unconfigured"


class OAuthProvidersView(SQLAdminBaseView):
    name = "OAuth Providers"
    icon = "fa-solid fa-right-to-bracket"
    category = "Settings"
    category_icon = "fa-solid fa-star"

    def _service(self) -> OAuthProviderService:
        session_maker = cast("async_sessionmaker[AsyncSession]", self._admin_ref.session_maker)
        return OAuthProviderService(SQLAlchemyUOW(session_maker))

    async def _render(  # noqa: PLR0913
        self,
        request: Request,
        *,
        success: str | None = None,
        error: str | None = None,
        open_builtin: str | None = None,
        builtin_overrides: dict[str, dict[str, Any]] | None = None,
        custom_form_mode: str | None = None,
        custom_form_values: dict[str, Any] | None = None,
        editing_has_secret: bool = False,
        status_code: int = status.HTTP_200_OK,
    ) -> Response:
        service = self._service()
        builtins, customs = await service.list_providers()
        public_url = await get_server_url(request, core_settings)
        callback_base = f"{public_url}{join_url_path(core_settings.api_path, 'oauth/callback')}"

        builtin_cards: list[dict[str, Any]] = []
        overrides = builtin_overrides or {}
        for provider in builtins:
            spec = BUILTIN_PROVIDER_SPECS[provider.name]
            status_label, status_class = _status_meta(provider)
            form_override = overrides.get(provider.name)
            builtin_cards.append(
                {
                    "name": provider.name,
                    "title": spec["title"],
                    "protocol": spec["protocol"],
                    "description": spec["description"],
                    "color": spec["color"],
                    "enabled": form_override["enabled"] if form_override is not None else provider.enabled,
                    "client_id": form_override["client_id"] if form_override is not None else provider.client_id,
                    "has_secret": provider.has_secret,
                    "status_label": status_label,
                    "status_class": status_class,
                    "callback_url": f"{callback_base}/{provider.name}",
                    "is_open": open_builtin == provider.name,
                }
            )

        custom_cards: list[dict[str, Any]] = []
        for provider in customs:
            status_label, status_class = _status_meta(provider)
            display_name = provider.display_name or provider.name
            custom_cards.append(
                {
                    "name": provider.name,
                    "display_name": display_name,
                    "monogram": display_name[:1].upper(),
                    "enabled": provider.enabled,
                    "client_id": provider.client_id,
                    "has_secret": provider.has_secret,
                    "issuer_url": provider.issuer_url or "",
                    "authorization_url": provider.authorization_url or "",
                    "token_url": provider.token_url or "",
                    "userinfo_url": provider.userinfo_url or "",
                    "jwks_uri": provider.jwks_uri or "",
                    "scopes": provider.scopes or DEFAULT_CUSTOM_SCOPES,
                    "use_pkce": provider.use_pkce,
                    "icon_url": provider.icon_url or "",
                    "button_color": provider.button_color or DEFAULT_CUSTOM_BUTTON_COLOR,
                    "token_mapping_json": _format_mapping_json(provider.token_mapping),
                    "userinfo_mapping_json": _format_mapping_json(provider.userinfo_mapping),
                    "protocol": "OIDC Discovery" if provider.issuer_url else "Custom OAuth2",
                    "endpoint_summary": provider.issuer_url or provider.authorization_url or "",
                    "status_label": status_label,
                    "status_class": status_class,
                    "callback_url": f"{callback_base}/{provider.name}",
                }
            )

        all_providers = [*builtins, *customs]
        enabled_count = sum(1 for item in all_providers if item.enabled)

        response = await self.templates.TemplateResponse(
            request,
            "sqladmin/oauth_providers.html",
            {
                "title": "OAuth Providers",
                "subtitle": "Configure built-in social logins and custom OAuth2 / OIDC identity providers.",
                "builtin_cards": builtin_cards,
                "custom_cards": custom_cards,
                "total_count": len(all_providers),
                "enabled_count": enabled_count,
                "public_url": public_url,
                "custom_form_mode": custom_form_mode,
                "custom_form": custom_form_values or _default_custom_form(),
                "editing_has_secret": editing_has_secret,
                "csrf_token": get_admin_csrf(request),
                "success": success,
                "error": error,
            },
            status_code=status_code,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @expose("/oauth-providers", methods=["GET", "POST"], identity="oauth_providers")
    @login_required
    async def oauth_providers_page(self, request: Request) -> Response:
        if request.method == "GET":
            return await self._handle_get(request)
        return await self._handle_post(request)

    async def _handle_get(self, request: Request) -> Response:
        edit_builtin = request.query_params.get("edit_builtin", "").strip()
        open_builtin = edit_builtin if edit_builtin in OAUTH_PROVIDER_NAMES else None

        custom_form_mode: str | None = None
        custom_form_values: dict[str, Any] | None = None
        editing_has_secret = False
        error: str | None = None

        edit_custom = request.query_params.get("edit_custom", "").strip()
        if edit_custom:
            try:
                provider = await self._service().get_by_name(edit_custom)
                if provider.is_custom:
                    custom_form_mode = "edit"
                    custom_form_values = _form_from_provider(provider)
                    editing_has_secret = provider.has_secret
                else:
                    open_builtin = provider.name
            except OAuthProviderNotFoundError:
                error = translate("OAuth provider not found")
        elif request.query_params.get("custom_form") == "create":
            custom_form_mode = "create"
            custom_form_values = _default_custom_form()

        return await self._render(
            request,
            error=error,
            open_builtin=open_builtin,
            custom_form_mode=custom_form_mode,
            custom_form_values=custom_form_values,
            editing_has_secret=editing_has_secret,
        )

    async def _handle_post(self, request: Request) -> Response:
        form = await request.form()
        if not is_valid_csrf(request, str(form.get("csrf_token", ""))):
            return await self._render(
                request,
                error=translate("Invalid CSRF token. Please reload the page and try again."),
                status_code=status.HTTP_403_FORBIDDEN,
            )

        action = str(form.get("action") or "").strip()
        handlers = {
            "toggle": lambda: self._handle_toggle(request, str(form.get("name") or "").strip()),
            "configure_builtin": lambda: self._handle_configure_builtin(request, form),
            "create_custom": lambda: self._handle_create_custom(request, form),
            "update_custom": lambda: self._handle_update_custom(request, form),
            "delete_custom": lambda: self._handle_delete_custom(request, str(form.get("name") or "").strip()),
        }
        handler = handlers.get(action)
        if handler is not None:
            return await handler()
        return await self._render(request, error=translate("Unsupported action."))

    async def _handle_toggle(self, request: Request, name: str) -> Response:
        try:
            updated = await self._service().toggle_provider(name)
        except (OAuthProviderNotFoundError, OAuthProviderValidationError) as exc:
            open_builtin = name if name in OAUTH_PROVIDER_NAMES else None
            return await self._render(request, error=str(exc), open_builtin=open_builtin)
        label = updated.display_name or BUILTIN_PROVIDER_SPECS.get(updated.name, {}).get("title", updated.name)
        msg = (
            translate("%(name)s has been enabled.", name=label)
            if updated.enabled
            else translate("%(name)s has been disabled.", name=label)
        )
        return await self._render(request, success=msg)

    async def _handle_delete_custom(self, request: Request, name: str) -> Response:
        try:
            await self._service().delete_custom(name)
        except (OAuthProviderNotFoundError, OAuthProviderValidationError) as exc:
            return await self._render(request, error=str(exc))
        return await self._render(
            request,
            success=translate("Custom provider '%(name)s' has been deleted.", name=name),
        )

    async def _handle_configure_builtin(self, request: Request, form: FormData) -> Response:
        name = str(form.get("name") or "").strip()
        payload = BuiltinOAuthProviderUpdate(
            enabled=form.get("enabled") in {"1", "on", "true"},
            client_id=str(form.get("client_id") or "").strip(),
            client_secret=str(form.get("client_secret") or ""),
        )
        try:
            updated = await self._service().update_builtin(name, payload)
        except (OAuthProviderNotFoundError, OAuthProviderValidationError) as exc:
            return await self._render(
                request,
                error=str(exc),
                open_builtin=name if name in OAUTH_PROVIDER_NAMES else None,
                builtin_overrides={name: {"enabled": payload.enabled, "client_id": payload.client_id}},
            )
        title = BUILTIN_PROVIDER_SPECS[updated.name]["title"]
        return await self._render(
            request,
            success=translate("%(name)s configuration saved.", name=title),
        )

    async def _handle_create_custom(self, request: Request, form: FormData) -> Response:
        values = _extract_custom_form(form)
        try:
            payload = _build_custom_payload(values)
            created = await self._service().create_custom(payload)
        except (OAuthProviderValidationError, OAuthProviderAlreadyExistsError) as exc:
            return await self._render(
                request,
                error=str(exc),
                custom_form_mode="create",
                custom_form_values=values,
            )
        return await self._render(
            request,
            success=translate(
                "Custom provider '%(name)s' created.",
                name=created.display_name or created.name,
            ),
        )

    async def _handle_update_custom(self, request: Request, form: FormData) -> Response:
        slug = str(form.get("original_name") or form.get("name") or "").strip()
        values = _extract_custom_form(form)
        values["name"] = slug
        editing_has_secret = False
        try:
            existing = await self._service().get_by_name(slug)
            editing_has_secret = existing.has_secret
            payload = _build_custom_payload(values)
            updated = await self._service().update_custom(slug, payload)
        except (OAuthProviderNotFoundError, OAuthProviderValidationError) as exc:
            return await self._render(
                request,
                error=str(exc),
                custom_form_mode="edit",
                custom_form_values=values,
                editing_has_secret=editing_has_secret,
            )
        return await self._render(
            request,
            success=translate(
                "Custom provider '%(name)s' updated.",
                name=updated.display_name or updated.name,
            ),
        )
