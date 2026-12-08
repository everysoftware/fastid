from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest
from starlette import status

from fastid.admin.config import admin_settings
from fastid.auth.dependencies import cookie_transport
from fastid.oauth.models import OAuthProvider
from tests.api.test_admin import _active_navigation_titles, _login_admin

if TYPE_CHECKING:
    from httpx import AsyncClient

    from fastid.auth.schemas import TokenResponse, UserDTO
    from fastid.database.uow import SQLAlchemyUOW


async def test_admin_mobile_drawer_markup_and_list_controls(
    admin_client: AsyncClient,
    user: UserDTO,
) -> None:
    await _login_admin(admin_client)

    admin_paths = [
        "/admin/",
        "/admin/user/list",
        f"/admin/user/details/{user.id}",
        f"/admin/user/edit/{user.id}",
        "/admin/user/create",
        "/admin/app/list",
        "/admin/app/create",
        "/admin/oauth-providers",
        "/admin/system-settings?tab=auth",
        "/admin/system-settings?tab=appearance",
        "/admin/system-settings?tab=notifications_tokens",
        "/admin/system-settings?tab=webhooks",
        "/admin/user-tools?tab=register",
        "/admin/user-tools?tab=token",
        "/admin/user-tools?tab=impersonate",
        "/admin/app-tools?tab=register",
        "/admin/app-tools?tab=token",
        "/admin/app-tools?tab=rotate",
        "/admin/template-editor?channel=email",
        "/admin/template-editor?channel=telegram",
    ]

    for path in admin_paths:
        res = await admin_client.get(path)
        assert res.status_code == status.HTTP_200_OK, f"Admin route failed: {path}"
        html = res.text
        assert "viewport-fit=cover" in html
        assert 'id="fid-admin-sidebar"' in html
        assert "data-admin-drawer-toggle" in html
        assert 'aria-controls="fid-admin-sidebar"' in html
        assert 'aria-expanded="false"' in html
        assert "data-admin-drawer-close" in html
        assert "fid-drawer-backdrop" in html
        assert "<!-- pragma:" not in html
        assert re.search(r">[^<]*aria-label=", html) is None

    assert _active_navigation_titles((await admin_client.get("/admin/")).text) == {"Overview"}

    user_list = await admin_client.get("/admin/user/list")
    assert "fid-list-actions-wrap" in user_list.text
    assert 'class="dropdown col-4"' not in user_list.text
    assert "fid-row-actions" in user_list.text


async def test_admin_and_frontend_responsive_assets(core_client: AsyncClient) -> None:
    admin_css = await core_client.get("/static/css/admin.css")
    assert admin_css.status_code == status.HTTP_200_OK
    css = admin_css.text
    assert ".fid-provider-grid" in css
    assert "align-items: start;" in css
    assert "transform: translateX(-104%)" in css
    assert "body.fid-drawer-open .fid-sidebar" in css
    assert "scrollbar-width: none;" in css
    assert "font-size: 16px !important;" in css
    assert "min-height: 44px;" in css
    assert "env(safe-area-inset-top)" in css
    assert "--fa-info-text:" in css
    assert "--fa-warning-text:" in css

    admin_js = await core_client.get("/static/js/admin.js")
    assert admin_js.status_code == status.HTTP_200_OK
    js = admin_js.text
    assert "initAdminDrawer" in js
    assert "fid-drawer-open" in js
    assert "Escape" in js
    assert "aria-expanded" in js

    fastid_css = await core_client.get("/static/css/fastid.css")
    assert fastid_css.status_code == status.HTTP_200_OK
    fcss = fastid_css.text
    assert ".divider::before, .divider::after" in fcss
    assert "body.has-custom-bg .action-shell .card" in fcss
    assert ".fid-provider-monogram[hidden]" in fcss
    assert "font-size: 16px !important;" in fcss
    assert "min-height: 44px;" in fcss
    assert "env(safe-area-inset-top)" in fcss


@pytest.mark.parametrize(
    "path",
    [
        "/login",
        "/register",
        "/restore",
        "/offline",
        "/terms",
        "/privacy",
    ],
)
async def test_public_frontend_pages_render_cleanly(
    frontend_client: AsyncClient,
    uow: SQLAlchemyUOW,
    path: str,
) -> None:
    await uow.oauth_providers.add(
        OAuthProvider(
            name="corp-sso",
            display_name="Corp SSO",
            is_custom=True,
            enabled=True,
            client_id="corp-client",
            client_secret="corp-secret",  # noqa: S106  # pragma: allowlist secret
            issuer_url="https://sso.example.com/realms/main",
            icon_url="https://sso.example.com/icon.svg",
            button_color="#2563eb",
        )
    )
    await uow.commit()

    res = await frontend_client.get(path)
    assert res.status_code == status.HTTP_200_OK
    assert "viewport-fit=cover" in res.text
    if path in {"/login", "/register"}:
        assert "Corp SSO" in res.text
        assert "this.nextElementSibling.hidden=false" in res.text
        assert "background: #eee;" not in res.text


@pytest.mark.parametrize(
    "path",
    [
        "/profile",
        "/settings",
        "/settings/two-factor",
        "/settings/passkeys",
    ],
)
async def test_authenticated_frontend_pages_render_cleanly(
    frontend_client: AsyncClient,
    user_token: TokenResponse,
    path: str,
) -> None:
    assert user_token.access_token is not None
    frontend_client.cookies.set(cookie_transport.name, user_token.access_token)
    res = await frontend_client.get(path)
    assert res.status_code == status.HTTP_200_OK
    assert "viewport-fit=cover" in res.text


async def test_admin_login_page_renders_cleanly(admin_client: AsyncClient) -> None:
    assert admin_settings.email
    res = await admin_client.get("/admin/login")
    assert res.status_code == status.HTTP_200_OK
    assert "viewport-fit=cover" in res.text
    assert "<!-- pragma:" not in res.text
    assert re.search(r">[^<]*aria-label=", res.text) is None
