import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from fastapi.responses import RedirectResponse
from starlette import status
from starlette.requests import Request
from starlette.responses import HTMLResponse

from fastid.auth.dependencies import UserDep, UserOrNoneDep, cookie_transport
from fastid.auth.schemas import OAuth2Callback
from fastid.core.config import core_settings
from fastid.core.dependencies import log
from fastid.core.urls import join_url_path
from fastid.database.schemas import PageDTO
from fastid.integrations.dependencies import TelegramWidgetDep
from fastid.integrations.schemas import TelegramCallback
from fastid.integrations.utils import generate_random_state
from fastid.oauth.dependencies import OAuthAccountsDep, oauth_state_transport
from fastid.oauth.exceptions import OAuthStateMismatchError
from fastid.oauth.schemas import InspectProviderResponse, OAuthAccountDTO

router = APIRouter(prefix="/oauth", tags=["OAuth"])


@router.get(
    "/inspect/{provider}",
    description="Inspect the provider",
    response_model=InspectProviderResponse,
    status_code=status.HTTP_200_OK,
)
async def oauth_inspect(
    service: OAuthAccountsDep,
    provider: str,
) -> Any:
    return await service.inspect(provider)


@router.get(
    "/login/{provider}",
    description="Redirects user to the provider's login page.",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
)
async def oauth_login(
    service: OAuthAccountsDep,
    provider: str,
) -> Any:
    if provider == "telegram":
        url = await service.get_login_url(provider)
        return RedirectResponse(status_code=status.HTTP_307_TEMPORARY_REDIRECT, url=url)
    state = generate_random_state()
    url = await service.get_login_url(provider, state)
    response = RedirectResponse(status_code=status.HTTP_307_TEMPORARY_REDIRECT, url=url)
    return oauth_state_transport.set_token(response, state)


@router.get(
    "/callback/telegram",
    status_code=status.HTTP_200_OK,
)
async def telegram_callback(
    service: OAuthAccountsDep,
    request: Request,
    user: UserOrNoneDep,
    callback: Annotated[TelegramCallback, Depends()],
) -> Any:
    log.info("OAuth callback received: request_url=%s", str(request.url))
    response: Response = RedirectResponse(url=join_url_path(core_settings.frontend_path, "authorize"))
    if user is not None:
        await service.connect(user, "telegram", callback)
        return RedirectResponse(url=join_url_path(core_settings.frontend_path, "settings"))
    token_response = await service.login("telegram", callback)
    at = token_response.access_token
    assert at is not None
    return cookie_transport.set_token(response, at)


@router.get(
    "/callback/{provider}",
    status_code=status.HTTP_200_OK,
)
async def oauth_get_callback(
    service: OAuthAccountsDep,
    request: Request,
    user: UserOrNoneDep,
    provider: str,
    callback: Annotated[OAuth2Callback, Depends()],
) -> Any:
    log.info("OAuth callback received: request_url=%s", str(request.url))
    expected_state = oauth_state_transport.get_token(request)
    if not expected_state or not callback.state or not secrets.compare_digest(expected_state, callback.state):
        raise OAuthStateMismatchError
    if user is not None:
        await service.connect(user, provider, callback)
        connect_response: Response = RedirectResponse(url=join_url_path(core_settings.frontend_path, "settings"))
        return oauth_state_transport.delete_token(connect_response)
    token_response = await service.login(provider, callback)
    at = token_response.access_token
    assert at is not None
    response: Response = RedirectResponse(url=join_url_path(core_settings.frontend_path, "authorize"))
    oauth_state_transport.delete_token(response)
    return cookie_transport.set_token(response, at)


@router.get(
    "/revoke/{provider}",
    status_code=status.HTTP_200_OK,
)
async def oauth_revoke(
    service: OAuthAccountsDep,
    user: UserDep,
    provider: str,
) -> Any:
    await service.revoke(user, provider)
    return RedirectResponse(url=join_url_path(core_settings.frontend_path, "settings"))


@router.get(
    "/redirect/telegram",
    status_code=status.HTTP_200_OK,
)
async def telegram_redirect(widget: TelegramWidgetDep) -> Any:
    async with widget:
        content = await widget.widget_html()
        return HTMLResponse(content=content)


@router.get(
    "/accounts",
    response_model=PageDTO[OAuthAccountDTO],
    status_code=status.HTTP_200_OK,
)
async def paginate(
    service: OAuthAccountsDep,
    user: UserDep,
) -> Any:
    return await service.paginate(user)
