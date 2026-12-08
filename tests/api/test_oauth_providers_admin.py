from __future__ import annotations

import re
from typing import TYPE_CHECKING

from starlette import status

from fastid.admin.config import admin_settings
from fastid.oauth.repositories import OAuthProviderNameSpecification

if TYPE_CHECKING:
    from httpx import AsyncClient

    from fastid.database.uow import SQLAlchemyUOW


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML"
    return match.group(1)


async def _login_admin(client: AsyncClient) -> None:
    assert admin_settings.password is not None
    response = await client.post(
        "/admin/login",
        data={"username": admin_settings.email, "password": admin_settings.password},
        follow_redirects=False,
    )
    assert response.status_code == status.HTTP_302_FOUND


async def test_admin_oauth_providers_requires_auth_and_renders_panel(admin_client: AsyncClient) -> None:
    anon = await admin_client.get("/admin/oauth-providers", follow_redirects=False)
    assert anon.status_code == status.HTTP_302_FOUND
    assert "/admin/login" in anon.headers["location"]

    await _login_admin(admin_client)
    page = await admin_client.get("/admin/oauth-providers")
    assert page.status_code == status.HTTP_200_OK
    assert page.headers.get("cache-control") == "no-store"
    assert "Built-in Providers" in page.text
    assert "Custom OAuth2 / OIDC Providers" in page.text
    for provider in ("Google", "Yandex", "VK", "Telegram"):
        assert provider in page.text
    for slug in ("google", "yandex", "vk", "telegram"):
        assert f"/api/v1/oauth/callback/{slug}" in page.text

    # Russian localization renders cleanly as well.
    ru_page = await admin_client.get("/admin/oauth-providers?lang=ru")
    assert ru_page.status_code == status.HTTP_200_OK
    assert "Встроенные провайдеры" in ru_page.text


async def test_admin_configure_builtin_provider_preserves_blank_secret_and_toggles(
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/oauth-providers")
    csrf = _extract_csrf(page.text)

    bad_csrf = await admin_client.post(
        "/admin/oauth-providers",
        data={"csrf_token": "wrong-token", "action": "toggle", "name": "google"},
    )
    assert bad_csrf.status_code == status.HTTP_403_FORBIDDEN

    # Configure Google with client_id and client_secret.
    save_res = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "configure_builtin",
            "name": "google",
            "client_id": "google-prod-id",
            "client_secret": "google-super-secret",  # pragma: allowlist secret
            "enabled": "1",
        },
    )
    assert save_res.status_code == status.HTTP_200_OK
    assert 'role="status"' in save_res.text

    google = await uow.oauth_providers.find(OAuthProviderNameSpecification("google"))
    assert google.enabled is True
    assert google.client_id == "google-prod-id"
    assert google.client_secret == "google-super-secret"  # noqa: S105  # pragma: allowlist secret

    # Leave client_secret blank on edit -> must keep existing secret.
    edit_blank = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "configure_builtin",
            "name": "google",
            "client_id": "google-prod-id-v2",
            "client_secret": "",
            "enabled": "1",
        },
    )
    assert edit_blank.status_code == status.HTTP_200_OK
    await uow.oauth_providers.refresh(google)
    assert google.client_id == "google-prod-id-v2"
    assert google.client_secret == "google-super-secret"  # noqa: S105  # pragma: allowlist secret

    # Quick toggle disables Google.
    toggle_off = await admin_client.post(
        "/admin/oauth-providers",
        data={"csrf_token": csrf, "action": "toggle", "name": "google"},
    )
    assert toggle_off.status_code == status.HTTP_200_OK
    await uow.oauth_providers.refresh(google)
    assert google.enabled is False

    # Enabling unconfigured Yandex without Client ID fails cleanly.
    toggle_empty = await admin_client.post(
        "/admin/oauth-providers",
        data={"csrf_token": csrf, "action": "toggle", "name": "yandex"},
    )
    assert toggle_empty.status_code == status.HTTP_200_OK
    assert 'role="alert"' in toggle_empty.text


async def test_admin_custom_provider_create_edit_toggle_delete_and_validation(
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/oauth-providers")
    csrf = _extract_csrf(page.text)

    # Reject built-in slug collision and unsafe URL.
    collision = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "create_custom",
            "display_name": "Fake Google",
            "name": "google",
            "client_id": "cid",
            "issuer_url": "https://sso.example.com",
            "enabled": "1",
        },
    )
    assert collision.status_code == status.HTTP_200_OK
    assert 'role="alert"' in collision.text

    bad_url = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "create_custom",
            "display_name": "Evil SSO",
            "name": "evil-sso",
            "client_id": "cid",
            "issuer_url": "javascript:alert(1)",
            "enabled": "1",
        },
    )
    assert bad_url.status_code == status.HTTP_200_OK
    assert 'role="alert"' in bad_url.text
    assert await uow.oauth_providers.find_or_none(OAuthProviderNameSpecification("evil-sso")) is None

    # Create valid custom provider.
    create_res = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "create_custom",
            "display_name": "Keycloak SSO",
            "name": "keycloak",
            "client_id": "kc-id",
            "client_secret": "kc-initial-secret",  # pragma: allowlist secret
            "issuer_url": "https://sso.example.com/realms/main",
            "scopes": "openid email profile groups",
            "use_pkce": "1",
            "icon_url": "https://sso.example.com/favicon.svg",
            "button_color": "#4f46e5",
            "enabled": "1",
        },
    )
    assert create_res.status_code == status.HTTP_200_OK
    assert 'role="status"' in create_res.text
    assert "Keycloak SSO" in create_res.text
    assert "/api/v1/oauth/callback/keycloak" in create_res.text

    created = await uow.oauth_providers.find(OAuthProviderNameSpecification("keycloak"))
    assert created.is_custom is True
    assert created.display_name == "Keycloak SSO"
    assert created.client_secret == "kc-initial-secret"  # noqa: S105  # pragma: allowlist secret
    assert created.scopes == "openid email profile groups"
    assert created.use_pkce is True
    assert created.button_color == "#4f46e5"

    # GET ?edit_custom=keycloak opens edit panel without exposing secret value.
    edit_get = await admin_client.get("/admin/oauth-providers?edit_custom=keycloak")
    assert edit_get.status_code == status.HTTP_200_OK
    assert "kc-initial-secret" not in edit_get.text
    assert 'id="custom-provider-panel"' in edit_get.text
    assert "Edit Custom Provider" in edit_get.text

    # Update custom provider leaving secret blank -> preserves existing secret.
    update_res = await admin_client.post(
        "/admin/oauth-providers",
        data={
            "csrf_token": csrf,
            "action": "update_custom",
            "original_name": "keycloak",
            "display_name": "Corporate Keycloak",
            "name": "keycloak",
            "client_id": "kc-id-v2",
            "client_secret": "",
            "issuer_url": "https://sso.example.com/realms/corp",
            "scopes": "openid email",
            "button_color": "#0ea5e9",
            "enabled": "1",
        },
    )
    assert update_res.status_code == status.HTTP_200_OK
    assert "Corporate Keycloak" in update_res.text

    await uow.oauth_providers.refresh(created)
    assert created.display_name == "Corporate Keycloak"
    assert created.client_id == "kc-id-v2"
    assert created.client_secret == "kc-initial-secret"  # noqa: S105  # pragma: allowlist secret
    assert created.use_pkce is False
    assert created.button_color == "#0ea5e9"

    # Refuse deleting built-in provider.
    del_builtin = await admin_client.post(
        "/admin/oauth-providers",
        data={"csrf_token": csrf, "action": "delete_custom", "name": "google"},
    )
    assert del_builtin.status_code == status.HTTP_200_OK
    assert 'role="alert"' in del_builtin.text

    # Delete custom provider.
    del_custom = await admin_client.post(
        "/admin/oauth-providers",
        data={"csrf_token": csrf, "action": "delete_custom", "name": "keycloak"},
    )
    assert del_custom.status_code == status.HTTP_200_OK
    assert 'role="status"' in del_custom.text
    assert await uow.oauth_providers.find_or_none(OAuthProviderNameSpecification("keycloak")) is None


async def test_oauth_providers_password_toggle_has_valid_attributes_without_leaked_comments(
    admin_client: AsyncClient,
) -> None:
    await _login_admin(admin_client)
    for lang in ("en", "ru"):
        page = await admin_client.get(f"/admin/oauth-providers?lang={lang}")
        assert page.status_code == status.HTTP_200_OK
        html = page.text

        assert "<!-- pragma:" not in html
        assert re.search(r">[^<]*aria-label=", html) is None

        toggle_buttons = re.findall(
            r'<button\b[^>]*class="fid-password-toggle"[^>]*>',
            html,
            flags=re.DOTALL,
        )
        # 4 built-in providers + 1 custom provider form
        assert len(toggle_buttons) == 5  # noqa: PLR2004
        for button_tag in toggle_buttons:
            assert "data-toggle-password=" in button_tag
            assert 'aria-pressed="false"' in button_tag
            assert "aria-label=" in button_tag
