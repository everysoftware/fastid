from collections.abc import Callable
from typing import Annotated

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from fastapi import Depends

from fastid.auth.server import ServerURLDep
from fastid.core.config import core_settings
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


def get_google_sso(redirect_uri: str, provider: OAuthProvider) -> GoogleSSO:
    if not provider.enabled:
        raise OAuthProviderDisabledError
    return GoogleSSO(
        provider.client_id,
        provider.client_secret,
        redirect_uri,
    )


def get_yandex_sso(redirect_uri: str, provider: OAuthProvider) -> YandexSSO:
    if not provider.enabled:
        raise OAuthProviderDisabledError
    return YandexSSO(
        provider.client_id,
        provider.client_secret,
        redirect_uri,
    )


def get_vk_sso(redirect_uri: str, provider: OAuthProvider) -> VKSSO:
    if not provider.enabled:
        raise OAuthProviderDisabledError
    return VKSSO(
        provider.client_id,
        provider.client_secret,
        redirect_uri,
    )


def get_telegram_sso(redirect_uri: str, provider: OAuthProvider) -> TelegramSSO:
    if not provider.enabled:
        raise OAuthProviderDisabledError
    return TelegramSSO(
        provider.client_id,
        provider.client_secret,
        redirect_uri,
    )


def get_custom_oidc_sso(redirect_uri: str, provider: OAuthProvider) -> GenericOIDCClient:
    if not provider.enabled:
        raise OAuthProviderDisabledError
    scopes = [scope for scope in (provider.scopes or DEFAULT_CUSTOM_SCOPES).split() if scope]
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
        scope=scopes,
        use_pkce=provider.use_pkce,
    )


def _make_provider_factory(
    factory: Callable[[str, OAuthProvider], OAuth2Client],
    redirect_uri: str,
    provider: OAuthProvider,
) -> Callable[[], OAuth2Client]:
    def _build() -> OAuth2Client:
        return factory(redirect_uri, provider)

    return _build


async def get_registry(server_url: ServerURLDep, uow: UOWDep) -> OAuth2Registry:
    registry = OAuth2Registry()
    callback_url = f"{server_url}{join_url_path(core_settings.api_path, 'oauth/callback')}"
    providers = await uow.oauth_providers.list_all()
    by_name = {provider.name: provider for provider in providers}

    builtin_factories: dict[str, Callable[[str, OAuthProvider], OAuth2Client]] = {
        "google": get_google_sso,
        "yandex": get_yandex_sso,
        "vk": get_vk_sso,
        "telegram": get_telegram_sso,
    }
    for name, factory in builtin_factories.items():
        provider = by_name.get(name)
        if provider is not None:
            registry.provider(name)(_make_provider_factory(factory, f"{callback_url}/{name}", provider))

    for provider in providers:
        if provider.is_custom and provider.name not in builtin_factories:
            registry.provider(provider.name)(
                _make_provider_factory(get_custom_oidc_sso, f"{callback_url}/{provider.name}", provider)
            )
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
