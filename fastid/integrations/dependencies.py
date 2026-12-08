from typing import Annotated

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from fastapi import Depends

from fastid.auth.server import ServerURLDep
from fastid.core.config import core_settings
from fastid.core.urls import join_url_path
from fastid.database.dependencies import UOWDep
from fastid.integrations.google.oauth import GoogleSSO
from fastid.integrations.registries import OAuth2Registry
from fastid.integrations.telegram.notifications import TelegramNotificationClient
from fastid.integrations.telegram.oauth import TelegramSSO
from fastid.integrations.vk.oauth import VKSSO
from fastid.integrations.yandex.oauth import YandexSSO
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


async def get_registry(server_url: ServerURLDep, uow: UOWDep) -> OAuth2Registry:
    registry = OAuth2Registry()
    callback_url = f"{server_url}{join_url_path(core_settings.api_path, 'oauth/callback')}"
    google = await get_oauth_provider(uow, "google")
    yandex = await get_oauth_provider(uow, "yandex")
    vk = await get_oauth_provider(uow, "vk")
    telegram = await get_oauth_provider(uow, "telegram")
    registry.provider("google")(lambda: get_google_sso(f"{callback_url}/google", google))
    registry.provider("yandex")(lambda: get_yandex_sso(f"{callback_url}/yandex", yandex))
    registry.provider("vk")(lambda: get_vk_sso(f"{callback_url}/vk", vk))
    registry.provider("telegram")(lambda: get_telegram_sso(f"{callback_url}/telegram", telegram))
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
