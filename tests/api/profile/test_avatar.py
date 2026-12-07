from io import BytesIO

import pytest
from httpx import AsyncClient
from PIL import Image
from starlette import status

from fastid.auth.dependencies import cookie_transport
from fastid.auth.schemas import TokenResponse


def avatar_image() -> bytes:
    out = BytesIO()
    Image.new("RGB", (640, 480), "green").save(out, "PNG")
    return out.getvalue()


async def test_avatar_roundtrip(client: AsyncClient, user_token: TokenResponse) -> None:
    headers = {
        "Authorization": f"Bearer {user_token.access_token}",
        "X-FastID-Avatar": "1",
        "Content-Type": "image/png",
    }
    response = await client.post("/users/me/avatar", content=avatar_image(), headers=headers)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["has_avatar"] is True
    response = await client.get("/users/me/avatar", headers=headers)
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(response.content)) as image:
        assert image.size == (256, 256)
        assert not image.getexif()
    response = await client.delete("/users/me/avatar", headers=headers)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["has_avatar"] is False
    response = await client.get("/users/me/avatar", headers=headers)
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize("content", [b"<svg></svg>", b"not an image", b"x" * (5 * 1024 * 1024 + 1)])
async def test_avatar_rejects_bad_upload(client: AsyncClient, user_token: TokenResponse, content: bytes) -> None:
    response = await client.post(
        "/users/me/avatar",
        content=content,
        headers={
            "Authorization": f"Bearer {user_token.access_token}",
            "X-FastID-Avatar": "1",
            "Content-Type": "image/png",
        },
    )
    assert response.status_code in {status.HTTP_400_BAD_REQUEST, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE}


async def test_avatar_rejects_cross_origin(client: AsyncClient, user_token: TokenResponse) -> None:
    response = await client.post(
        "/users/me/avatar",
        content=avatar_image(),
        headers={
            "Authorization": f"Bearer {user_token.access_token}",
            "X-FastID-Avatar": "1",
            "Content-Type": "image/png",
            "Origin": "https://another.example",
        },
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_account_pages_split(frontend_client: AsyncClient, user_token: TokenResponse) -> None:
    assert user_token.access_token is not None
    frontend_client.cookies.set(cookie_transport.name, user_token.access_token)
    profile = await frontend_client.get("/profile")
    settings = await frontend_client.get("/settings")
    assert profile.status_code == settings.status_code == status.HTTP_200_OK
    assert 'id="avatarForm"' in profile.text
    assert 'id="editProfileForm"' in profile.text
    assert "change-password" not in profile.text
    assert 'id="editProfileForm"' not in settings.text
    assert "change-password" in settings.text
    assert 'href="/settings"' in profile.text
    assert 'class="account-menu"' in settings.text


async def test_avatar_is_private(client: AsyncClient, user_token: TokenResponse, user_su_token: TokenResponse) -> None:
    headers = {
        "Authorization": f"Bearer {user_token.access_token}",
        "X-FastID-Avatar": "1",
        "Content-Type": "image/png",
    }
    response = await client.post("/users/me/avatar", content=avatar_image(), headers=headers)
    assert response.status_code == status.HTTP_200_OK
    response = await client.get("/users/me/avatar", headers={"Authorization": f"Bearer {user_su_token.access_token}"})
    assert response.status_code == status.HTTP_404_NOT_FOUND
    response = await client.get("/users/me/avatar")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    response = await client.get("/users/me/avatar", headers={**headers, "Sec-Fetch-Site": "same-site"})
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_avatar_requires_explicit_request(client: AsyncClient, user_token: TokenResponse) -> None:
    headers = {"Authorization": f"Bearer {user_token.access_token}", "Content-Type": "image/png"}
    response = await client.post("/users/me/avatar", content=avatar_image(), headers=headers)
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_avatar_origin_supports_public_url_with_path() -> None:
    from starlette.requests import Request

    from fastid.profile.avatars import avatar_request

    request = Request({"type": "http", "headers": [(b"origin", b"https://id.example"), (b"x-fastid-avatar", b"1")]})
    avatar_request(request, "https://id.example/fastid", mutation=True)
