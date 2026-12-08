from typing import Annotated

import httpx
from fastapi import Depends

from fastid.auth.dependencies import cookie_transport
from fastid.auth.server import ServerURLDep
from fastid.database.dependencies import UOWDep
from fastid.integrations.dependencies import OAuth2RegistryDep
from fastid.oauth.avatar_service import OAuthAvatarService
from fastid.oauth.use_cases import OAuthUseCases
from fastid.security.transport import CookieTransport

avatar_http_client: httpx.AsyncClient | None = None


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
