import pytest
from httpx import AsyncClient
from starlette import status

from fastid.settings.utils import runtime_settings


@pytest.mark.parametrize(("path", "title"), [("/terms", "Terms of Service"), ("/privacy", "Privacy Policy")])
async def test_legal_pages_public(frontend_client: AsyncClient, path: str, title: str) -> None:
    response = await frontend_client.get(path)
    assert response.status_code == status.HTTP_200_OK
    assert title in response.text
    assert 'href="/terms"' in response.text
    assert 'href="/privacy"' in response.text
    assert "Draft" in response.text


@pytest.mark.parametrize("lang", ["en", "ru"])
@pytest.mark.parametrize("path", ["/terms", "/privacy"])
async def test_legal_pages_render_clickable_mailto_links(
    frontend_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    lang: str,
) -> None:
    contact_email = "privacy@example.com"
    monkeypatch.setenv("FASTID_LEGAL_CONTACT_EMAIL", contact_email)
    monkeypatch.setenv("FASTID_LEGAL_IS_DRAFT", "true")
    runtime_settings.reset()

    response = await frontend_client.get(f"{path}?lang={lang}")
    assert response.status_code == status.HTTP_200_OK
    assert f'<a href="mailto:{contact_email}">{contact_email}</a>' in response.text
    assert "&lt;a href=" not in response.text


@pytest.mark.parametrize("lang", ["en", "ru"])
async def test_privacy_policy_escapes_special_characters_in_legal_fields(
    frontend_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    lang: str,
) -> None:
    raw_email = 'ops+"<script>alert(1)</script>@example.com'
    raw_operator = 'Acme & <Operators> "Inc."'
    monkeypatch.setenv("FASTID_LEGAL_CONTACT_EMAIL", raw_email)
    monkeypatch.setenv("FASTID_LEGAL_OPERATOR_NAME", raw_operator)
    monkeypatch.setenv("FASTID_LEGAL_IS_DRAFT", "true")
    runtime_settings.reset()

    response = await frontend_client.get(f"/privacy?lang={lang}")
    assert response.status_code == status.HTTP_200_OK
    assert "<script>alert(1)</script>" not in response.text
    assert "<Operators>" not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text
    assert "Acme &amp; &lt;Operators&gt;" in response.text
    assert '<a href="mailto:ops+&#34;&lt;script&gt;alert(1)&lt;/script&gt;@example.com">' in response.text
    assert "&lt;a href=" not in response.text


async def test_registration_links_fastid_policies(frontend_client: AsyncClient) -> None:
    response = await frontend_client.get("/register")
    assert response.status_code == status.HTTP_200_OK
    assert 'href="/terms"' in response.text
    assert 'href="/privacy"' in response.text
    assert 'id="form1Example3" required' in response.text


async def test_root_keeps_login_redirect_and_home_is_public(frontend_client: AsyncClient) -> None:
    root = await frontend_client.get("/", follow_redirects=False)
    assert root.status_code in {status.HTTP_302_FOUND, status.HTTP_307_TEMPORARY_REDIRECT}
    assert root.headers["location"] == "/login"

    home = await frontend_client.get("/home")
    assert home.status_code == status.HTTP_200_OK
    assert 'href="/login"' in home.text
    assert 'href="/privacy"' in home.text
    assert 'href="/terms"' in home.text
    assert "Google API Services User Data Policy" in home.text

    home_ru = await frontend_client.get("/home?lang=ru")
    assert home_ru.status_code == status.HTTP_200_OK
    assert "Назначение сервиса" in home_ru.text


async def test_privacy_policy_details_google_limited_use(frontend_client: AsyncClient) -> None:
    en = await frontend_client.get("/privacy?lang=en")
    assert en.status_code == status.HTTP_200_OK
    assert "Google API Services User Data Policy" in en.text
    assert "Limited Use" in en.text

    ru = await frontend_client.get("/privacy?lang=ru")
    assert ru.status_code == status.HTTP_200_OK
    assert "Limited Use" in ru.text
