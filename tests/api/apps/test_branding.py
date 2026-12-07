import pytest
from httpx import AsyncClient
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.schemas import TokenResponse
from tests import mocks


async def test_app_branding_roundtrip(client: AsyncClient, user_su_token: TokenResponse) -> None:
    branding = {
        "logo_url": "/static/apps/playground.svg",
        "description": "OAuth playground",
        "homepage_url": "https://example.com",
        "privacy_policy_url": "https://example.com/privacy",
        "terms_of_service_url": "https://example.com/terms",
    }
    headers = {"Authorization": f"Bearer {user_su_token.access_token}"}
    response = await client.post(
        "/apps", json={**mocks.APP_CREATE.model_dump(mode="json"), **branding}, headers=headers
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert all(response.json().get(key) == value for key, value in branding.items())
    app = AppDTO.model_validate_json(response.content)
    response = await client.patch(f"/apps/{app.id}", json={"logo_url": None}, headers=headers)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["logo_url"] is None
    assert response.json()["description"] == branding["description"]


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:image/svg+xml,test", "//another.example/logo.svg"])
async def test_app_logo_rejects_unsafe_urls(client: AsyncClient, user_su_token: TokenResponse, url: str) -> None:
    response = await client.post(
        "/apps",
        json={**mocks.APP_CREATE.model_dump(mode="json"), "logo_url": url},
        headers={"Authorization": f"Bearer {user_su_token.access_token}"},
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
