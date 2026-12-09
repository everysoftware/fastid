from __future__ import annotations

import datetime
import json
import re
import secrets
import unicodedata
from collections import OrderedDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit
from uuid import UUID

from jinja2 import TemplateError
from jinja2.sandbox import SandboxedEnvironment

from fastid.admin.constants import CYRILLIC_SLUG, DEFAULT_SAMPLE_CONTEXT, TEMPLATE_SLUG_RE
from fastid.auth.dependencies import cookie_transport
from fastid.core.config import branding_settings, core_settings
from fastid.core.dependencies import get_server_url
from fastid.core.i18n import translate
from fastid.database.uow import SQLAlchemyUOW
from fastid.notify.utils import collect_email_templates, collect_telegram_templates
from fastid.oauth.constants import DEFAULT_CUSTOM_BUTTON_COLOR, DEFAULT_CUSTOM_SCOPES
from fastid.oauth.schemas import CustomOAuthProviderPayload, OAuthProviderDTO
from fastid.oauth.utils import parse_mapping_json
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.settings.schemas import ResolvedSettingDTO, SettingGroup

if TYPE_CHECKING:
    from starlette.datastructures import FormData
    from starlette.requests import Request

    from fastid.auth.models import User
    from fastid.database.models import EmailTemplate, TelegramTemplate


def get_admin_csrf(request: Request) -> str:
    token = request.session.get("admin_csrf")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        request.session["admin_csrf"] = token
    return token


def is_valid_csrf(request: Request, submitted: str) -> bool:
    expected = request.session.get("admin_csrf")
    if not isinstance(expected, str) or not expected:
        return False
    return secrets.compare_digest(expected.encode(), submitted.encode())


async def resolve_current_browser_user(request: Request, session_maker: Any) -> User | None:
    token = cookie_transport.get_token(request)
    if not token:
        return None
    server_url = await get_server_url(request, core_settings)
    try:
        payload = jwt_backend.validate("access", token, issuer=server_url)
    except JWTError:
        return None
    if payload.oauth_client_id is not None or not payload.sub:
        return None
    try:
        user_id = UUID(payload.sub)
    except ValueError:
        return None
    async with SQLAlchemyUOW(session_maker) as uow:
        user = await uow.users.get_or_none(user_id)
        if user is not None:
            uow.session.expunge(user)
        return user


def serialize_claims(claims: dict[str, Any]) -> str:
    formatted: dict[str, Any] = {}
    for key, value in claims.items():
        if isinstance(value, datetime.datetime):
            formatted[key] = int(value.timestamp())
        else:
            formatted[key] = value
    return json.dumps(formatted, indent=2, ensure_ascii=False)


def generate_app_slug(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name.lower().translate(CYRILLIC_SLUG))
    ascii_name = normalized.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-") or "app"


def valid_redirect_uris(value: str) -> bool:
    for uri in value.split(";"):
        if not uri or any(char.isspace() for char in uri):
            return False
        try:
            parsed = urlsplit(uri)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                return False
            if parsed.fragment or "#" in uri or "\\" in uri:
                return False
            _ = parsed.port
        except ValueError:
            return False
    return True


def build_template_sandbox_env() -> SandboxedEnvironment:
    env = SandboxedEnvironment(autoescape=True)
    env.globals["from_name"] = branding_settings.notify_from
    env.globals["_"] = translate
    return env


def to_namespace(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{k: to_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [to_namespace(item) for item in value]
    return value


def parse_preview_context_json(raw: str) -> tuple[dict[str, Any], str | None]:
    text = raw.strip()
    if not text:
        return dict(DEFAULT_SAMPLE_CONTEXT), None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return {}, translate("Invalid preview JSON context: %(err)s", err=exc.msg)
    if not isinstance(parsed, dict):
        return {}, translate("Preview context must be a JSON object.")
    return parsed, None


def default_templates_map(channel: str) -> dict[str, EmailTemplate | TelegramTemplate]:
    if channel == "email":
        return {tpl.slug: tpl for tpl in collect_email_templates()}
    return {tpl.slug: tpl for tpl in collect_telegram_templates()}


def validate_template_input(channel: str, slug: str, subject: str, source: str) -> str | None:
    if not TEMPLATE_SLUG_RE.match(slug):
        return translate("Slug must contain lowercase letters, digits, hyphens, or underscores.")
    if channel == "email" and not subject:
        return translate("Email subject is required.")
    if not source.strip():
        return translate("Template source cannot be empty.")
    try:
        env = build_template_sandbox_env()
        env.parse(source)
        if channel == "email":
            env.parse(subject)
    except TemplateError as exc:
        return translate("Template syntax error: %(err)s", err=str(exc))
    return None


def format_mapping_json(mapping: dict[str, str] | None) -> str:
    if not mapping:
        return ""
    return json.dumps(mapping, indent=2)


def default_custom_provider_form() -> dict[str, Any]:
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


def form_from_oauth_provider(provider: OAuthProviderDTO) -> dict[str, Any]:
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
        "token_mapping_json": format_mapping_json(provider.token_mapping),
        "userinfo_mapping_json": format_mapping_json(provider.userinfo_mapping),
        "enabled": provider.enabled,
    }


def extract_custom_provider_form(form: FormData) -> dict[str, Any]:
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


def build_custom_provider_payload(values: dict[str, Any]) -> CustomOAuthProviderPayload:
    payload_data = {k: v for k, v in values.items() if k not in {"token_mapping_json", "userinfo_mapping_json"}}
    payload_data["token_mapping"] = parse_mapping_json(
        values.get("token_mapping_json"), field_label="Token mapping JSON"
    )
    payload_data["userinfo_mapping"] = parse_mapping_json(
        values.get("userinfo_mapping_json"), field_label="Userinfo mapping JSON"
    )
    return CustomOAuthProviderPayload(**payload_data)


def oauth_provider_status_meta(provider: OAuthProviderDTO) -> tuple[str, str]:
    if provider.enabled and provider.client_id.strip():
        return "Active", "is-active"
    if provider.enabled:
        return "Enabled (Missing ID)", "is-warning"
    if provider.client_id.strip():
        return "Configured (Disabled)", "is-configured"
    return "Not configured", "is-unconfigured"


def parse_setting_group(raw: str | None) -> SettingGroup:
    if raw:
        try:
            return SettingGroup(raw)
        except ValueError:
            pass
    return SettingGroup.auth


def group_setting_sections(
    items: list[ResolvedSettingDTO],
    *,
    exclude_prefix: str | None = None,
) -> list[tuple[str, list[ResolvedSettingDTO]]]:
    sections: OrderedDict[str, list[ResolvedSettingDTO]] = OrderedDict()
    for item in items:
        if exclude_prefix and item.definition.key.startswith(exclude_prefix):
            continue
        sections.setdefault(item.definition.section, []).append(item)
    return list(sections.items())
