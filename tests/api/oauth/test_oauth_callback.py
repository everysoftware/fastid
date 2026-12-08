from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from starlette import status

from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.database.uow import SQLAlchemyUOW
from fastid.integrations.schemas import UserinfoResponse
from fastid.oauth.dependencies import oauth_state_transport
from fastid.oauth.repositories import UserAccountPageSpecification
from tests import mocks


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_authorize(client: AsyncClient, provider: str, openid: UserinfoResponse) -> None:
    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=openid.model_copy(deep=True))
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(f"/oauth/callback/{provider}", params=params)
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert response.cookies.get(oauth_state_transport.name) in (None, "")


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_rejects_unverified_local_user_email_linking(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    provider: str,
    openid: UserinfoResponse,
) -> None:
    assert user.email is not None
    cloned = openid.model_copy(deep=True)
    cloned.userinfo.email = user.email.upper()
    cloned.userinfo.email_verified = True

    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=cloned)
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(f"/oauth/callback/{provider}", params=params)
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["type"] == "oauth_account_linking_required"
    linked = await uow.oauth_accounts.count(UserAccountPageSpecification(user.id))
    assert linked == 0


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_rejects_unverified_provider_email_linking(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    provider: str,
    openid: UserinfoResponse,
) -> None:
    record = await uow.users.get(user.id)
    record.verify()
    await uow.commit()

    cloned = openid.model_copy(deep=True)
    cloned.userinfo.email = user.email
    cloned.userinfo.email_verified = False

    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=cloned)
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(f"/oauth/callback/{provider}", params=params)
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["type"] == "oauth_account_linking_required"
    linked = await uow.oauth_accounts.count(UserAccountPageSpecification(user.id))
    assert linked == 0


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_authorize_verified_email_exists(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    provider: str,
    openid: UserinfoResponse,
) -> None:
    assert user.email is not None
    record = await uow.users.get(user.id)
    record.verify()
    await uow.commit()

    cloned = openid.model_copy(deep=True)
    cloned.userinfo.email = user.email.upper()
    cloned.userinfo.email_verified = True

    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=cloned)
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(f"/oauth/callback/{provider}", params=params)
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    linked = await uow.oauth_accounts.count(UserAccountPageSpecification(user.id))
    assert linked == 1


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_connect(
    client: AsyncClient,
    user_token: TokenResponse,
    provider: str,
    openid: UserinfoResponse,
) -> None:
    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=openid.model_copy(deep=True))
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(
            f"/oauth/callback/{provider}",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert f"{oauth_state_transport.name}=" in response.headers.get("set-cookie", "")


@pytest.mark.parametrize("scenario", ["missing_cookie", "missing_state", "mismatched_state"])
async def test_oauth_callback_rejects_unbound_or_mismatched_state(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
    scenario: str,
) -> None:
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=mocks.GOOGLE_OPENID.model_copy(deep=True))
    params = {"code": "attacker-code"}
    if scenario != "missing_state":
        params["state"] = "attacker-state"
    if scenario == "mismatched_state":
        client.cookies.set(oauth_state_transport.name, "victim-session-state")
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
    ):
        response = await client.get(
            "/oauth/callback/google",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["type"] == "oauth_state_mismatch"
    authorize_mock.assert_not_awaited()
    userinfo_mock.assert_not_awaited()
    assert await uow.oauth_accounts.count(UserAccountPageSpecification(user.id)) == 0


@pytest.mark.parametrize(
    ("provider", "openid"),
    [("google", mocks.GOOGLE_OPENID), ("yandex", mocks.YANDEX_OPENID), ("vk", mocks.VK_OPENID)],
)
async def test_oauth_callback_double_connect(
    client: AsyncClient,
    user_token: TokenResponse,
    provider: str,
    openid: UserinfoResponse,
) -> None:
    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=openid.model_copy(deep=True))
    with (
        patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
        patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
        patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
    ):
        client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
        response = await client.get(
            f"/oauth/callback/{provider}",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
        assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT

        client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
        response = await client.get(
            f"/oauth/callback/{provider}",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
        client.cookies.delete(oauth_state_transport.name)
        assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_telegram_callback_register(client: AsyncClient) -> None:
    params = mocks.TELEGRAM_CALLBACK.model_dump(mode="json", exclude_unset=True)
    userinfo_mock = AsyncMock(return_value=mocks.TELEGRAM_OPENID)
    with (
        patch("fastid.integrations.telegram.login.TelegramLoginWidget.verify", new=userinfo_mock),
    ):
        response = await client.get(
            "/oauth/callback/telegram",
            params=params,
        )
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT


async def test_telegram_callback_connect(client: AsyncClient, user_token: TokenResponse) -> None:
    params = mocks.TELEGRAM_CALLBACK.model_dump(mode="json", exclude_unset=True)
    userinfo_mock = AsyncMock(return_value=mocks.TELEGRAM_OPENID)
    with (
        patch("fastid.integrations.telegram.login.TelegramLoginWidget.verify", new=userinfo_mock),
    ):
        response = await client.get(
            "/oauth/callback/telegram",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
