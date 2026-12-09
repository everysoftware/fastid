from collections.abc import Callable
from typing import Annotated

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from fastapi import Depends

from fastid.core.config import core_settings
from fastid.core.dependencies import ServerURLDep
from fastid.core.urls import join_url_path
from fastid.database.dependencies import UOWDep
from fastid.integrations.base.oauth import OAuth2Client
from fastid.integrations.custom.oauth import GenericOIDCClient
from fastid.integrations.google.oauth import GoogleSSO
from fastid.integrations.registries import OAuth2Registry
from fastid.integrations.telegram.notifications import TelegramNotificationClient
from fastid.integrations.telegram.oauth import TelegramSSO
from fastid.integrations.vk.oauth import VKSSO
from fastid.integrations.yandex.oauth import YandexSSO
from fastid.oauth.constants import DEFAULT_CUSTOM_SCOPES
from fastid.oauth.exceptions import OAuthProviderDisabledError
from fastid.oauth.models import OAuthProvider
from fastid.oauth.repositories import OAuthProviderNameSpecification
from fastid.settings.utils import runtime_settings


async def get_oauth_provider(uow: UOWDep, name: str) -> OAuthProvider:
    return await uow.oauth_providers.find(OAuthProviderNameSpecification(name))


BUILTIN_CLIENT_CLASSES: dict[str, type[OAuth2Client]] = {
    "google": GoogleSSO,
    "yandex": YandexSSO,
    "vk": VKSSO,
    "telegram": TelegramSSO,
}


def build_oauth_client(redirect_uri: str, provider: OAuthProvider) -> OAuth2Client:
    """Build an OAuth2/OIDC client from an OAuthProvider DB record (built-in or custom)."""
    if not provider.enabled:
        raise OAuthProviderDisabledError
    scopes = [scope for scope in (provider.scopes or "").split() if scope] or None

    builtin_cls = BUILTIN_CLIENT_CLASSES.get(provider.name)
    if builtin_cls is not None and not provider.is_custom:
        return builtin_cls(
            provider.client_id,
            provider.client_secret,
            redirect_uri,
            scope=scopes,
            use_pkce=provider.use_pkce if provider.scopes is not None else None,
            token_mapping=provider.token_mapping,
            userinfo_mapping=provider.userinfo_mapping,
        )

    return GenericOIDCClient(
        name=provider.name,
        title=provider.display_name or provider.name,
        client_id=provider.client_id,
        client_secret=provider.client_secret,
        redirect_uri=redirect_uri,
        issuer_url=provider.issuer_url,
        authorization_url=provider.authorization_url,
        token_url=provider.token_url,
        userinfo_url=provider.userinfo_url,
        jwks_uri=provider.jwks_uri,
        scope=scopes or DEFAULT_CUSTOM_SCOPES.split(),
        use_pkce=provider.use_pkce,
        token_mapping=provider.token_mapping,
        userinfo_mapping=provider.userinfo_mapping,
    )


def _make_provider_factory(
    redirect_uri: str,
    provider: OAuthProvider,
) -> Callable[[], OAuth2Client]:
    def _build() -> OAuth2Client:
        return build_oauth_client(redirect_uri, provider)

    return _build


async def get_registry(server_url: ServerURLDep, uow: UOWDep) -> OAuth2Registry:
    registry = OAuth2Registry()
    callback_url = f"{server_url}{join_url_path(core_settings.api_path, 'oauth/callback')}"
    providers = await uow.oauth_providers.list_all()
    for provider in providers:
        registry.provider(provider.name)(_make_provider_factory(f"{callback_url}/{provider.name}", provider))
    return registry


OAuth2RegistryDep = Annotated[OAuth2Registry, Depends(get_registry)]


def create_telegram_bot() -> Bot | None:
    """Create a configured Telegram Bot, or return None when notifications are disabled."""
    if not runtime_settings.get_bool("integrations.telegram_notification_enabled"):
        return None
    token = runtime_settings.get_str("integrations.telegram_bot_token").strip()
    if not token:
        return None
    return Bot(
        token,
        default=DefaultBotProperties(parse_mode="Markdown"),
    )


def get_bot() -> Bot | None:
    """Return an optional pre-built Bot; production builds it lazily when sending."""
    return None


def get_telegram_nc(bot: Annotated[Bot | None, Depends(get_bot)]) -> TelegramNotificationClient:
    return TelegramNotificationClient(bot, bot_factory=create_telegram_bot)


TelegramNotificationsDep = Annotated[TelegramNotificationClient, Depends(get_telegram_nc)]
