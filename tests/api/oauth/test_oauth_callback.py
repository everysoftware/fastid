import json
import time
from typing import Any
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient
from starlette import status

from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.database.uow import SQLAlchemyUOW
from fastid.integrations.schemas import UserinfoResponse
from fastid.integrations.telegram.oauth import TelegramSSO
from fastid.integrations.utils import generate_pkce_verifier
from fastid.oauth.dependencies import oauth_state_transport
from fastid.oauth.repositories import ProviderAccountSpecification, UserAccountPageSpecification
from tests import mocks


@pytest.mark.parametrize(
    ("provider", "openid"),
    [
        ("google", mocks.GOOGLE_OPENID),
        ("yandex", mocks.YANDEX_OPENID),
        ("vk", mocks.VK_OPENID),
        ("telegram", mocks.TELEGRAM_OPENID),
    ],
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
        patch("fastid.integrations.telegram.oauth.TelegramSSO.userinfo", new=userinfo_mock),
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
    [
        ("google", mocks.GOOGLE_OPENID),
        ("yandex", mocks.YANDEX_OPENID),
        ("vk", mocks.VK_OPENID),
        ("telegram", mocks.TELEGRAM_OPENID),
    ],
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
        patch("fastid.integrations.telegram.oauth.TelegramSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(
            f"/oauth/callback/{provider}",
            headers={"Authorization": f"Bearer {user_token.access_token}"},
            params=params,
        )
    client.cookies.delete(oauth_state_transport.name)
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert f"{oauth_state_transport.name}=" in response.headers.get("set-cookie", "")


@pytest.mark.parametrize("provider", ["google", "telegram"])
@pytest.mark.parametrize("scenario", ["missing_cookie", "missing_state", "mismatched_state"])
async def test_oauth_callback_rejects_unbound_or_mismatched_state(  # noqa: PLR0913
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
    provider: str,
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
        patch("fastid.integrations.telegram.oauth.TelegramSSO.userinfo", new=userinfo_mock),
    ):
        response = await client.get(
            f"/oauth/callback/{provider}",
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
    [
        ("google", mocks.GOOGLE_OPENID),
        ("yandex", mocks.YANDEX_OPENID),
        ("vk", mocks.VK_OPENID),
        ("telegram", mocks.TELEGRAM_OPENID),
    ],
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
        patch("fastid.integrations.telegram.oauth.TelegramSSO.userinfo", new=userinfo_mock),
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


def _telegram_oidc_transport(
    *,
    audience: str = "telegram-client-id",
    issuer: str = "https://oauth.telegram.org",
    sub: str = "987654321",
    expected_verifier: str | None = None,
    wrong_signature: bool = False,
) -> httpx.MockTransport:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048) if wrong_signature else private_key
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "tg-test-key"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"

    now = int(time.time())
    id_token = jwt.encode(
        {
            "iss": issuer,
            "aud": audience,
            "sub": sub,
            "name": "Pavel Durov",
            "preferred_username": "durov",
            "picture": "https://t.me/i/userpic/320/durov.jpg",
            "iat": now,
            "exp": now + 300,
        },
        signing_key,
        algorithm="RS256",
        headers={"kid": "tg-test-key"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth.telegram.org/token":
            if expected_verifier is not None:
                form = parse_qs(request.content.decode())
                assert form["code_verifier"] == [expected_verifier]
            return httpx.Response(
                200,
                json={
                    "access_token": "tg-access-token",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "id_token": id_token,
                },
            )
        if str(request.url) == "https://oauth.telegram.org/.well-known/jwks.json":
            return httpx.Response(200, json={"keys": [jwk]})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


async def test_telegram_oidc_callback_login_and_register(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    TelegramSSO.clear_jwks_cache()
    login_response = await client.get("/oauth/login/telegram")
    assert login_response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    state = login_response.cookies.get(oauth_state_transport.name)
    assert state is not None
    expected_verifier = generate_pkce_verifier(state, "telegram-client-secret")

    telegram_user_id = 987654321
    transport = _telegram_oidc_transport(sub=str(telegram_user_id), expected_verifier=expected_verifier)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    client.cookies.set(oauth_state_transport.name, state)
    response = await client.get(
        "/oauth/callback/telegram",
        params={"code": "telegram-auth-code", "state": state},
    )
    client.cookies.delete(oauth_state_transport.name)
    TelegramSSO.clear_jwks_cache()

    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert response.cookies.get("fastidaccesstoken") is not None
    account = await uow.oauth_accounts.find(ProviderAccountSpecification("telegram", str(telegram_user_id)))
    created_user = await uow.users.get(account.user_id)
    assert created_user.telegram_id == telegram_user_id
    assert created_user.first_name == "Pavel"
    assert created_user.last_name == "Durov"


async def test_telegram_oidc_callback_connect(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    TelegramSSO.clear_jwks_cache()
    login_response = await client.get(
        "/oauth/login/telegram",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
    )
    assert login_response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    state = login_response.cookies.get(oauth_state_transport.name)
    assert state is not None
    expected_verifier = generate_pkce_verifier(state, "telegram-client-secret")

    telegram_user_id = 1122334455
    transport = _telegram_oidc_transport(sub=str(telegram_user_id), expected_verifier=expected_verifier)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    client.cookies.set(oauth_state_transport.name, state)
    response = await client.get(
        "/oauth/callback/telegram",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        params={"code": "telegram-connect-code", "state": state},
    )
    client.cookies.delete(oauth_state_transport.name)
    TelegramSSO.clear_jwks_cache()

    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    linked_user = await uow.users.get(user.id)
    assert linked_user.telegram_id == telegram_user_id
    assert await uow.oauth_accounts.count(UserAccountPageSpecification(user.id)) == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"wrong_signature": True},
        {"audience": "wrong-client-id"},
        {"issuer": "https://evil.example.com"},
    ],
)
async def test_telegram_oidc_callback_rejects_invalid_id_token(  # noqa: PLR0913
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
    monkeypatch: pytest.MonkeyPatch,
    kwargs: dict[str, Any],
) -> None:
    TelegramSSO.clear_jwks_cache()
    transport = _telegram_oidc_transport(**kwargs)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    response = await client.get(
        "/oauth/callback/telegram",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        params={"code": "telegram-code", "state": mocks.OAUTH_STATE},
    )
    client.cookies.delete(oauth_state_transport.name)
    TelegramSSO.clear_jwks_cache()

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["type"] == "oauth_callback_error"
    assert await uow.oauth_accounts.count(UserAccountPageSpecification(user.id)) == 0
