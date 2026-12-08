from __future__ import annotations

from io import BytesIO
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image
from starlette import status

from fastid.auth.dependencies import cookie_transport
from fastid.auth.schemas import OpenID, TokenResponse, UserDTO
from fastid.integrations.schemas import UserinfoResponse
from fastid.oauth import dependencies as oauth_deps
from fastid.oauth.dependencies import oauth_state_transport
from fastid.oauth.repositories import ProviderAccountSpecification
from fastid.profile.avatars import AVATAR_SIZE, process_avatar_image
from tests import mocks

if TYPE_CHECKING:
    from fastid.database.uow import SQLAlchemyUOW


def _image_bytes(image_format: str = "PNG", color: str = "teal") -> bytes:
    out = BytesIO()
    Image.new("RGB", (400, 300), color).save(out, image_format)
    return out.getvalue()


def _userinfo(
    *,
    account_id: str,
    email: str | None = "oauth-avatar@example.com",
    email_verified: bool = True,
    picture: str | None = "https://cdn.example.com/avatars/user.png",
) -> UserinfoResponse:
    return UserinfoResponse(
        userinfo=OpenID(
            id=account_id,
            email=email,
            email_verified=email_verified,
            first_name="Alex",
            last_name="Rivera",
            picture=picture,
        ),
        userinfo_raw={},
    )


async def _run_oauth_callback(
    client: AsyncClient,
    provider: str,
    userinfo: UserinfoResponse,
    *,
    access_token: str | None = None,
) -> httpx.Response:
    params = mocks.OAUTH_CALLBACK.model_dump(mode="json", exclude_unset=True)
    authorize_mock = AsyncMock(return_value=mocks.LOGIN_RESPONSE)
    userinfo_mock = AsyncMock(return_value=userinfo.model_copy(deep=True))
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    client.cookies.set(oauth_state_transport.name, mocks.OAUTH_STATE)
    try:
        with (
            patch("fastid.integrations.base.oauth.OAuth2Client.login", new=authorize_mock),
            patch("fastid.integrations.base.oauth.OAuth2Client.userinfo", new=userinfo_mock),
            patch("fastid.integrations.vk.oauth.VKSSO.userinfo", new=userinfo_mock),
            patch("fastid.integrations.telegram.oauth.TelegramSSO.userinfo", new=userinfo_mock),
        ):
            return await client.get(f"/oauth/callback/{provider}", headers=headers, params=params)
    finally:
        client.cookies.delete(oauth_state_transport.name)


@pytest.mark.parametrize("provider", ["google", "yandex", "vk", "telegram"])
async def test_oauth_register_imports_avatar_automatically(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    requested_urls: list[str] = []
    source_png = _image_bytes("PNG", color="navy")

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, content=source_png, headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as avatar_client:
        monkeypatch.setattr(oauth_deps, "avatar_http_client", avatar_client)
        userinfo = _userinfo(
            account_id=f"{provider}-new-user-1",
            email=None if provider == "telegram" else f"{provider}-new@example.com",
            picture=f"https://cdn.example.com/{provider}.png",
        )
        response = await _run_oauth_callback(client, provider, userinfo)

    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert requested_urls == [f"https://cdn.example.com/{provider}.png"]

    account = await uow.oauth_accounts.find(ProviderAccountSpecification(provider, f"{provider}-new-user-1"))
    created_user = await uow.users.get(account.user_id)
    assert created_user.has_avatar is True
    assert created_user.avatar_image is not None

    access_token = response.cookies.get(cookie_transport.name)
    assert access_token is not None
    avatar_res = await client.get(
        "/users/me/avatar",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert avatar_res.status_code == status.HTTP_200_OK
    assert avatar_res.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(avatar_res.content)) as saved:
        assert saved.format == "WEBP"
        assert saved.size == AVATAR_SIZE


async def test_oauth_login_imports_avatar_when_existing_user_has_none_and_skips_when_present(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requested_urls: list[str] = []
    first_avatar_jpg = _image_bytes("JPEG", color="purple")
    second_avatar_png = _image_bytes("PNG", color="orange")

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        if str(request.url).endswith("first.jpg"):
            return httpx.Response(200, content=first_avatar_jpg, headers={"Content-Type": "image/jpeg"})
        return httpx.Response(200, content=second_avatar_png, headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as avatar_client:
        monkeypatch.setattr(oauth_deps, "avatar_http_client", avatar_client)

        # First login has no picture -> user created without avatar.
        first_res = await _run_oauth_callback(
            client,
            "google",
            _userinfo(account_id="google-existing-1", email="existing1@example.com", picture=None),
        )
        assert first_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert requested_urls == []

        account = await uow.oauth_accounts.find(ProviderAccountSpecification("google", "google-existing-1"))
        user_record = await uow.users.get(account.user_id)
        assert user_record.has_avatar is False

        # Second login provides a picture -> imported automatically.
        client.cookies.delete(cookie_transport.name)
        second_res = await _run_oauth_callback(
            client,
            "google",
            _userinfo(
                account_id="google-existing-1",
                email="existing1@example.com",
                picture="https://cdn.example.com/first.jpg",
            ),
        )
        assert second_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert requested_urls == ["https://cdn.example.com/first.jpg"]

        await uow.users.refresh(user_record)
        assert user_record.has_avatar is True
        saved_avatar = user_record.avatar_image

        # Third login with a different picture -> MUST NOT overwrite or make any HTTP request.
        client.cookies.delete(cookie_transport.name)
        third_res = await _run_oauth_callback(
            client,
            "google",
            _userinfo(
                account_id="google-existing-1",
                email="existing1@example.com",
                picture="https://cdn.example.com/second.png",
            ),
        )
        assert third_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert requested_urls == ["https://cdn.example.com/first.jpg"]

        await uow.users.refresh(user_record)
        assert user_record.avatar_image == saved_avatar


async def test_oauth_connect_imports_avatar_only_when_missing(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requested_urls: list[str] = []
    imported_png = _image_bytes("PNG", color="green")

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, content=imported_png, headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as avatar_client:
        monkeypatch.setattr(oauth_deps, "avatar_http_client", avatar_client)

        # User starts with no avatar; connecting Google imports it.
        connect_google = await _run_oauth_callback(
            client,
            "google",
            _userinfo(account_id="connect-g-1", picture="https://cdn.example.com/connect-g.png"),
            access_token=user_token.access_token,
        )
        assert connect_google.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert requested_urls == ["https://cdn.example.com/connect-g.png"]

        user_record = await uow.users.get(user.id)
        assert user_record.has_avatar is True

        # Replace with a manual avatar and connect Yandex; existing manual avatar must remain untouched.
        manual_avatar = process_avatar_image(_image_bytes("PNG", color="red"))
        user_record.avatar_image = manual_avatar
        await uow.commit()

        connect_yandex = await _run_oauth_callback(
            client,
            "yandex",
            _userinfo(account_id="connect-y-1", picture="https://cdn.example.com/connect-y.png"),
            access_token=user_token.access_token,
        )
        assert connect_yandex.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert requested_urls == ["https://cdn.example.com/connect-g.png"]

        await uow.users.refresh(user_record)
        assert user_record.avatar_image == manual_avatar


async def test_oauth_verified_email_linking_preserves_existing_avatar(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert user.email is not None
    manual_avatar = process_avatar_image(_image_bytes("PNG", color="yellow"))
    user_record = await uow.users.get(user.id)
    user_record.verify()
    user_record.avatar_image = manual_avatar
    await uow.commit()

    called = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, content=_image_bytes("PNG"), headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as avatar_client:
        monkeypatch.setattr(oauth_deps, "avatar_http_client", avatar_client)
        client.cookies.delete(cookie_transport.name)
        res = await _run_oauth_callback(
            client,
            "google",
            _userinfo(
                account_id="linked-g-1",
                email=user.email,
                email_verified=True,
                picture="https://cdn.example.com/should-not-fetch.png",
            ),
        )

    assert res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert not called
    await uow.users.refresh(user_record)
    assert user_record.avatar_image == manual_avatar


@pytest.mark.parametrize(
    "picture_url",
    [
        "https://cdn.example.com/not-found.png",
        "https://cdn.example.com/timeout.png",
        "https://127.0.0.1/ssrf.png",
        "http://cdn.example.com/insecure.png",
        "https://cdn.example.com/corrupt.png",
    ],
)
async def test_oauth_succeeds_when_avatar_import_fails(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
    picture_url: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("timeout.png"):
            msg = "timed out"
            raise httpx.ConnectTimeout(msg, request=request)
        if url.endswith("corrupt.png"):
            return httpx.Response(200, content=b"invalid-bytes", headers={"Content-Type": "image/png"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as avatar_client:
        monkeypatch.setattr(oauth_deps, "avatar_http_client", avatar_client)
        client.cookies.delete(cookie_transport.name)
        res = await _run_oauth_callback(
            client,
            "google",
            _userinfo(
                account_id=f"broken-{picture_url}",
                email=f"broken-{hash(picture_url)}@example.com",
                picture=picture_url,
            ),
        )

    assert res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert res.cookies.get(cookie_transport.name) is not None
    account = await uow.oauth_accounts.find(ProviderAccountSpecification("google", f"broken-{picture_url}"))
    created_user = await uow.users.get(account.user_id)
    assert created_user.has_avatar is False
