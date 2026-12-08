import json
import re
from collections.abc import Iterator

import pytest
from httpx import AsyncClient
from starlette import status

from fastid.auth.dependencies import cookie_transport
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.frontend.pwa import MAX_SHORT_NAME_LENGTH
from fastid.settings.utils import runtime_settings


@pytest.fixture(autouse=True)
def _reset_runtime_settings() -> Iterator[None]:
    runtime_settings.reset()
    yield
    runtime_settings.reset()


async def test_web_manifest_defaults_and_icons(frontend_client: AsyncClient) -> None:
    response = await frontend_client.get("/manifest.webmanifest")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"].startswith("application/manifest+json")
    assert response.headers["cache-control"] == "no-cache"

    manifest = response.json()
    assert manifest["name"] == "FastID"
    assert manifest["short_name"] == "FastID"
    assert manifest["start_url"] == "/"
    assert manifest["scope"] == "/"
    assert manifest["display"] == "standalone"
    assert manifest["background_color"] == "#ffffff"
    assert manifest["theme_color"] == "#216b38"

    icons = manifest["icons"]
    sizes = {icon["sizes"] for icon in icons}
    purposes = {icon["purpose"] for icon in icons}
    assert {"192x192", "512x512"}.issubset(sizes)
    assert {"any", "maskable"}.issubset(purposes)

    for icon in icons:
        icon_res = await frontend_client.get(icon["src"])
        assert icon_res.status_code == status.HTTP_200_OK
        assert icon_res.headers["content-type"] == "image/png"

    apple_icon_res = await frontend_client.get("/static/icons/apple-touch-icon.png")
    assert apple_icon_res.status_code == status.HTTP_200_OK
    assert apple_icon_res.headers["content-type"] == "image/png"


async def test_web_manifest_reflects_runtime_branding_and_locale(
    frontend_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_BRANDING_TITLE", "Acme Identity Hub")
    monkeypatch.setenv("FASTID_APPEARANCE_ACCENT_COLOR", "#0f766e")

    response = await frontend_client.get("/manifest.webmanifest?lang=ru")
    assert response.status_code == status.HTTP_200_OK

    manifest = response.json()
    assert manifest["name"] == "Acme Identity Hub"
    assert len(manifest["short_name"]) <= MAX_SHORT_NAME_LENGTH
    assert manifest["theme_color"] == "#0f766e"
    assert "Acme Identity Hub" in manifest["description"]
    assert "Безопасная аутентификация" in manifest["description"]


async def test_service_worker_headers_and_security_rules(frontend_client: AsyncClient) -> None:
    response = await frontend_client.get("/sw.js")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["service-worker-allowed"] == "/"

    body = response.text
    assert "caches.delete" in body
    assert 'request.mode === "navigate"' in body
    assert "isCacheableStaticPath" in body
    assert "isSensitivePath" in body

    for sensitive_prefix in ("/api/", "/admin/", "/oauth/", "/login", "/register", "/logout", "/authorize", "/profile"):
        assert sensitive_prefix in body

    precache_match = re.search(r"const PRECACHE_URLS = (\[.*?\]);", body, re.DOTALL)
    assert precache_match is not None
    precache_urls = json.loads(precache_match.group(1))
    assert "/offline" in precache_urls
    for url in precache_urls:
        assert not url.startswith(("/api/", "/admin/", "/oauth/", "/login", "/register", "/profile"))
        asset_res = await frontend_client.get(url)
        assert asset_res.status_code == status.HTTP_200_OK, f"Precache asset failed: {url}"


async def test_offline_page_renders_in_en_and_ru(core_client: AsyncClient) -> None:
    en_res = await core_client.get("/offline?lang=en")
    assert en_res.status_code == status.HTTP_200_OK
    assert "You are offline" in en_res.text
    assert "Try again" in en_res.text
    assert "offlineRetryBtn" in en_res.text
    assert "FastID" in en_res.text

    ru_res = await core_client.get("/offline?lang=ru")
    assert ru_res.status_code == status.HTTP_200_OK
    assert "Вы не в сети" in ru_res.text
    assert "Повторить" in ru_res.text

    manifest_res = await core_client.get("/manifest.webmanifest")
    assert manifest_res.status_code == status.HTTP_200_OK
    sw_res = await core_client.get("/sw.js")
    assert sw_res.status_code == status.HTTP_200_OK


async def test_pages_include_pwa_meta_tags_and_sw_registration(
    frontend_client: AsyncClient,
    admin_client: AsyncClient,
) -> None:
    login_res = await frontend_client.get("/login")
    assert login_res.status_code == status.HTTP_200_OK
    html = login_res.text
    assert '<link rel="manifest" href="/manifest.webmanifest">' in html
    assert '<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">' in html
    assert '<meta name="theme-color" content="#216b38">' in html
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in html
    assert '<meta name="mobile-web-app-capable" content="yes">' in html
    assert '<meta name="apple-mobile-web-app-status-bar-style" content="default">' in html
    assert "/static/js/base.js?v=" in html

    admin_login_res = await admin_client.get("/admin/login")
    assert admin_login_res.status_code == status.HTTP_200_OK
    assert '<link rel="manifest" href="/manifest.webmanifest">' in admin_login_res.text
    assert '<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">' in admin_login_res.text

    base_js_res = await frontend_client.get("/static/js/base.js")
    assert base_js_res.status_code == status.HTTP_200_OK
    assert "serviceWorker" in base_js_res.text
    assert "register('/sw.js'" in base_js_res.text


async def test_offline_page_never_renders_authenticated_user_data(
    frontend_client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    assert user_token.access_token is not None
    frontend_client.cookies.set(cookie_transport.name, user_token.access_token)
    response = await frontend_client.get("/offline")
    assert response.status_code == status.HTTP_200_OK
    assert "You are offline" in response.text
    if user.email:
        assert user.email not in response.text
    assert "account-menu" not in response.text
