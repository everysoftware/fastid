import re

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.config import auth_settings
from fastid.database.models import App
from fastid.security.jwt import jwt_backend
from tests.api.test_admin import _active_navigation_titles, _extract_csrf, _login_admin
from tests.dependencies import get_test_cache


async def test_app_tools_require_authentication(admin_client: AsyncClient) -> None:
    for path in ("/admin/app-tools", "/admin/app/action/generate-token", "/admin/app/action/rotate-secret"):
        response = await admin_client.get(path, follow_redirects=False)
        assert response.status_code == status.HTTP_302_FOUND
        assert "/admin/login" in response.headers["location"]
    for action in ("register", "token", "rotate"):
        response = await admin_client.post("/admin/app-tools", data={"action": action})
        assert response.status_code == status.HTTP_302_FOUND


async def test_app_tools_register_token_and_rotate(  # noqa: PLR0915
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("fastid.admin.views.app_tools.create_cache", get_test_cache)
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/app-tools")
    assert page.status_code == status.HTTP_200_OK
    assert page.headers["cache-control"] == "no-store"
    csrf = _extract_csrf(page.text)
    form = {
        "action": "register",
        "csrf_token": csrf,
        "name": "Tools App",
        "slug": "tools-app",
        "redirect_uris": "https://example.com/callback;http://localhost:9000/callback",
        "logo_url": "/static/img/logo.svg",
        "is_active": "on",
    }
    assert (
        await admin_client.post("/admin/app-tools", data={**form, "csrf_token": "bad"})
    ).status_code == status.HTTP_403_FORBIDDEN
    registered = await admin_client.post("/admin/app-tools", data=form)
    assert registered.status_code == status.HTTP_200_OK
    assert "OAuth application registered" in registered.text
    async with session_factory() as session:
        app = (await session.execute(select(App).where(App.slug == "tools-app"))).scalar_one()
        original = AppDTO.model_validate(app)
        assert len(app.client_secret) >= 40  # noqa: PLR2004
        assert app.logo_url == form["logo_url"]
    assert original.client_secret in registered.text
    duplicate = await admin_client.post("/admin/app-tools", data=form)
    assert "already exists" in duplicate.text
    token_form = {
        "action": "token",
        "csrf_token": csrf,
        "app_id": str(app.id),
        "ttl_seconds": "900",
        "scope": "custom read",
    }
    token_response = await admin_client.post("/admin/app-tools", data=token_form)
    match = re.search(r'id="generated-token-value"[^>]*>([^<]+)</pre>', token_response.text)
    assert match is not None
    signed_token = match.group(1).strip()
    payload = jwt_backend.validate("access", signed_token, issuer=auth_settings.server_url or "http://testserver")
    assert payload.sub == str(app.id)
    assert payload.scope == "custom read"
    decoded = jwt.decode(signed_token, options={"verify_signature": False})
    assert decoded["sub"] == str(app.id)
    assert decoded["scope"] == "custom read"
    assert decoded["exp"] - decoded["iat"] == 900  # noqa: PLR2004
    assert "oauth_client_id" not in decoded or decoded["oauth_client_id"] is None
    for ttl in ("abc", "59", "2592001"):
        rejected = await admin_client.post("/admin/app-tools", data={**token_form, "ttl_seconds": ttl})
        assert 'id="generated-token-value"' not in rejected.text
        assert "TTL must be" in rejected.text
    credentials = {
        "grant_type": "client_credentials",
        "client_id": original.client_id,
        "client_secret": original.client_secret,
    }
    assert (await admin_client.post("/api/v1/token", data=credentials)).status_code == status.HTTP_200_OK
    rotation = {"action": "rotate", "csrf_token": csrf, "app_id": str(app.id)}
    bad_csrf = await admin_client.post(
        "/admin/app-tools", data={**rotation, "csrf_token": "bad", "confirm_rotation": "on"}
    )
    assert bad_csrf.status_code == status.HTTP_403_FORBIDDEN
    unconfirmed = await admin_client.post("/admin/app-tools", data=rotation)
    assert "Confirm client secret rotation" in unconfirmed.text
    assert (await admin_client.post("/api/v1/token", data=credentials)).status_code == status.HTTP_200_OK
    rotated = await admin_client.post("/admin/app-tools", data={**rotation, "confirm_rotation": "on"})
    assert "Client secret rotated" in rotated.text
    assert rotated.headers["cache-control"] == "no-store"
    assert (await admin_client.post("/api/v1/token", data=credentials)).status_code == status.HTTP_401_UNAUTHORIZED
    async with session_factory() as session:
        updated = (await session.execute(select(App).where(App.id == app.id))).scalar_one()
        assert updated.client_id == original.client_id
        assert updated.redirect_uris == original.redirect_uris
        assert updated.client_secret != original.client_secret
        assert updated.client_secret in rotated.text
        credentials["client_secret"] = updated.client_secret
    assert (await admin_client.post("/api/v1/token", data=credentials)).status_code == status.HTTP_200_OK
    async with session_factory() as session:
        updated = (await session.execute(select(App).where(App.id == app.id))).scalar_one()
        updated.is_active = False
        await session.commit()
    inactive = await admin_client.post("/admin/app-tools", data=token_form)
    assert "inactive application" in inactive.text
    assert 'id="generated-token-value"' not in inactive.text
    reload_page = await admin_client.get(f"/admin/app-tools?tab=rotate&app_id={app.id}")
    assert credentials["client_secret"] not in reload_page.text


@pytest.mark.parametrize(
    "redirect",
    [
        "https://user:pass@example.com/cb",  # pragma: allowlist secret
        "https://example.com/cb#fragment",
        "https://example.com/c b",
        "https://example.com/cb ",
        "https://@example.com/cb",
        "javascript:alert(1)",
        "https://",
    ],
)
async def test_app_tools_reject_invalid_redirects(admin_client: AsyncClient, redirect: str) -> None:
    await _login_admin(admin_client)
    csrf = _extract_csrf((await admin_client.get("/admin/app-tools")).text)
    response = await admin_client.post(
        "/admin/app-tools",
        data={
            "action": "register",
            "csrf_token": csrf,
            "name": "Invalid",
            "slug": "invalid-redirect",
            "redirect_uris": redirect,
        },
    )
    assert "Enter absolute HTTP(S)" in response.text
    assert "OAuth application registered" not in response.text


async def test_app_tools_service_only_and_branding_validation(admin_client: AsyncClient) -> None:
    await _login_admin(admin_client)
    csrf = _extract_csrf((await admin_client.get("/admin/app-tools")).text)
    form = {
        "action": "register",
        "csrf_token": csrf,
        "name": "Service",
        "slug": "service-tools",
        "redirect_uris": "",
        "is_active": "on",
    }
    invalid = await admin_client.post("/admin/app-tools", data={**form, "homepage_url": "javascript:alert(1)"})
    assert "valid application URLs" in invalid.text
    response = await admin_client.post("/admin/app-tools", data=form)
    assert "OAuth application registered" in response.text


@pytest.mark.parametrize(("action", "tab"), [("generate-token", "token"), ("rotate-secret", "rotate")])
async def test_app_tools_actions_preserve_selection(admin_client: AsyncClient, action: str, tab: str) -> None:
    await _login_admin(admin_client)
    selected_id = "01910000-0000-7000-8000-000000000001"
    response = await admin_client.get(f"/admin/app/action/{action}?pks={selected_id},another", follow_redirects=False)
    assert response.status_code == status.HTTP_302_FOUND
    assert f"tab={tab}" in response.headers["location"]
    assert f"app_id={selected_id}" in response.headers["location"]
    assert "another" not in response.headers["location"]


@pytest.mark.parametrize("action", ["token", "rotate"])
async def test_app_tools_reject_unknown_application(admin_client: AsyncClient, action: str) -> None:
    await _login_admin(admin_client)
    csrf = _extract_csrf((await admin_client.get("/admin/app-tools")).text)
    response = await admin_client.post(
        "/admin/app-tools", data={"action": action, "csrf_token": csrf, "app_id": "invalid", "confirm_rotation": "on"}
    )
    assert response.status_code == status.HTTP_200_OK
    assert "Select a valid OAuth application." in response.text


@pytest.mark.parametrize("tab", ["register", "token", "rotate"])
@pytest.mark.parametrize(
    ("locale", "expected_titles", "heading"),
    [
        ("en", {"Settings", "App Tools"}, "App Tools"),
        ("ru", {"Настройки", "Инструменты приложений"}, "Инструменты приложений"),
    ],
)
async def test_app_tools_active_navigation_and_localized_errors(
    admin_client: AsyncClient, tab: str, locale: str, expected_titles: set[str], heading: str
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get(f"/admin/app-tools?tab={tab}&lang={locale}")
    assert page.status_code == status.HTTP_200_OK
    assert _active_navigation_titles(page.text) == expected_titles
    assert heading in page.text
    assert page.headers["content-language"] == locale
    assert 'aria-current="page"' in page.text
    assert "—" not in page.text
    assert "data-add-redirect-label=" in page.text
    assert "data-remove-redirect-label=" in page.text

    rejected = await admin_client.post(
        f"/admin/app-tools?tab={tab}&lang={locale}", data={"action": tab, "csrf_token": "wrong"}
    )
    assert rejected.status_code == status.HTTP_403_FORBIDDEN
    assert _active_navigation_titles(rejected.text) == expected_titles
    assert rejected.headers["cache-control"] == "no-store"
    if locale == "ru":
        assert "Session CSRF token expired" not in rejected.text


@pytest.mark.parametrize(
    ("name", "slug"),
    [("Мой тестовый сервис", "moy-testovyy-servis"), ("Café & Identity", "cafe-identity"), ("🔑", "app")],
)
@pytest.mark.parametrize("slug_source", ["server", "browser"])
async def test_app_tools_generate_unique_slugs(
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    name: str,
    slug: str,
    slug_source: str,
) -> None:
    await _login_admin(admin_client)
    csrf = _extract_csrf((await admin_client.get("/admin/app-tools")).text)
    browser_generated = slug_source == "browser"
    form = {
        "action": "register",
        "csrf_token": csrf,
        "name": name,
        "slug": slug if browser_generated else "",
        "auto_slug": "on" if browser_generated else "",
        "is_active": "on",
    }
    for _ in range(2):
        response = await admin_client.post("/admin/app-tools", data=form)
        assert "OAuth application registered" in response.text
    async with session_factory() as session:
        slugs = set((await session.execute(select(App.slug).where(App.name == name))).scalars())
    assert slugs == {slug, f"{slug}-2"}


async def test_app_tools_preserve_manual_slug_and_reject_duplicate(
    admin_client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await _login_admin(admin_client)
    csrf = _extract_csrf((await admin_client.get("/admin/app-tools")).text)
    form = {"action": "register", "csrf_token": csrf, "name": "My app", "slug": "custom.slug"}
    response = await admin_client.post("/admin/app-tools", data=form)
    assert "OAuth application registered" in response.text
    duplicate = await admin_client.post("/admin/app-tools", data=form)
    assert "already exists" in duplicate.text
    async with session_factory() as session:
        slugs = list((await session.execute(select(App.slug).where(App.name == "My app"))).scalars())
    assert slugs == ["custom.slug"]
