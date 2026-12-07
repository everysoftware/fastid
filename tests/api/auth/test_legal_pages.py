import pytest
from httpx import AsyncClient
from starlette import status


@pytest.mark.parametrize(("path", "title"), [("/terms", "Terms of Service"), ("/privacy", "Privacy Policy")])
async def test_legal_pages_public(frontend_client: AsyncClient, path: str, title: str) -> None:
    response = await frontend_client.get(path)
    assert response.status_code == status.HTTP_200_OK
    assert title in response.text
    assert 'href="/terms"' in response.text
    assert 'href="/privacy"' in response.text
    assert "Draft" in response.text


async def test_registration_links_fastid_policies(frontend_client: AsyncClient) -> None:
    response = await frontend_client.get("/register")
    assert response.status_code == status.HTTP_200_OK
    assert 'href="/terms"' in response.text
    assert 'href="/privacy"' in response.text
    assert 'id="form1Example3" required' in response.text
