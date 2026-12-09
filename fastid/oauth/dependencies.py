from typing import Annotated

import httpx
from fastapi import Depends

from fastid.auth.dependencies import cookie_transport
from fastid.core.config import core_settings
from fastid.core.dependencies import ServerURLDep
from fastid.core.urls import join_url_path
from fastid.database.dependencies import UOWDep
from fastid.database.schemas import Sorting
from fastid.integrations.dependencies import OAuth2RegistryDep
from fastid.oauth.avatar_service import OAuthAvatarService
from fastid.oauth.constants import BUILTIN_PROVIDER_SPECS, DEFAULT_CUSTOM_BUTTON_COLOR
from fastid.oauth.schemas import UIProviderMeta, UIProviderMetaEntry
from fastid.oauth.use_cases import OAuthUseCases
from fastid.security.transport import CookieTransport

avatar_http_client: httpx.AsyncClient | None = None

_BASE_OAUTH_URL = join_url_path(core_settings.api_path, "oauth")
_BASE_AUTHORIZATION_URL = f"{_BASE_OAUTH_URL}/login"
_BASE_REVOKE_URL = f"{_BASE_OAUTH_URL}/revoke"
_DEFAULT_UI_META = UIProviderMeta(
    providers={
        name: UIProviderMetaEntry(
            name=name,
            title=BUILTIN_PROVIDER_SPECS[name]["title"],
            display_name=BUILTIN_PROVIDER_SPECS[name]["title"],
            icon=BUILTIN_PROVIDER_SPECS[name]["icon"],
            color=BUILTIN_PROVIDER_SPECS[name]["color"],
            button_color=BUILTIN_PROVIDER_SPECS[name]["color"],
            is_custom=False,
            authorization_url=f"{_BASE_AUTHORIZATION_URL}/{name}",
            revoke_url=f"{_BASE_REVOKE_URL}/{name}",
            enabled=False,
        )
        for name in ("google", "telegram", "yandex", "vk")
    }
)


def get_avatar_service() -> OAuthAvatarService:
    return OAuthAvatarService(http_client=avatar_http_client)


OAuthAvatarDep = Annotated[OAuthAvatarService, Depends(get_avatar_service)]


def get_oauth_use_cases(
    uow: UOWDep,
    registry: OAuth2RegistryDep,
    server_url: ServerURLDep,
    avatar_service: OAuthAvatarDep,
) -> OAuthUseCases:
    return OAuthUseCases(
        uow=uow,
        registry=registry,
        server_url=server_url,
        avatar_service=avatar_service,
    )


OAuthAccountsDep = Annotated[OAuthUseCases, Depends(get_oauth_use_cases)]
oauth_state_transport = CookieTransport(
    name="fastidoauthstate",
    scheme_name="OAuthStateCookie",
    max_age=600,
    secure=cookie_transport.secure,
)


async def get_ui_meta(uow: UOWDep) -> UIProviderMeta:
    meta = _DEFAULT_UI_META.model_copy(deep=True)
    providers = await uow.oauth_providers.list_all(sorting=Sorting(field="created_at", order="asc"))
    by_name = {provider.name: provider for provider in providers}

    for name, entry in meta.providers.items():
        if (db_provider := by_name.get(name)) is not None:
            entry.enabled = db_provider.enabled

    for provider in sorted(
        (item for item in providers if item.is_custom and item.name not in meta.providers),
        key=lambda item: (item.display_name or item.name).lower(),
    ):
        title = provider.display_name or provider.name.title()
        color = provider.button_color or DEFAULT_CUSTOM_BUTTON_COLOR
        meta.providers[provider.name] = UIProviderMetaEntry(
            name=provider.name,
            title=title,
            display_name=title,
            icon="",
            icon_url=provider.icon_url,
            color=color,
            button_color=color,
            is_custom=True,
            authorization_url=f"{_BASE_AUTHORIZATION_URL}/{provider.name}",
            revoke_url=f"{_BASE_REVOKE_URL}/{provider.name}",
            enabled=provider.enabled,
        )
    return meta


ProvidersMetaDep = Annotated[UIProviderMeta, Depends(get_ui_meta)]
