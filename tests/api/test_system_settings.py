import re
from collections.abc import Iterator

import pytest
from httpx import AsyncClient
from starlette import status

from fastid.admin.config import admin_settings
from fastid.database.uow import SQLAlchemyUOW
from fastid.settings.repositories import SystemSettingKeySpecification
from fastid.settings.schemas import SettingGroup, SettingSource
from fastid.settings.service import SystemSettingsService
from fastid.settings.utils import runtime_settings

# Minimal valid 1x1 transparent PNG bytes.
PNG_1X1_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture(autouse=True)
def _reset_runtime_settings() -> Iterator[None]:
    runtime_settings.reset()
    yield
    runtime_settings.reset()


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


@pytest.mark.parametrize("tab", ["auth", "appearance", "notifications_tokens", "webhooks"])
async def test_admin_system_settings_tabs_render(admin_client: AsyncClient, tab: str) -> None:
    await _login_admin(admin_client)
    res = await admin_client.get(f"/admin/system-settings?tab={tab}")
    assert res.status_code == status.HTTP_200_OK
    assert "System Settings" in res.text
    assert f'name="group" value="{tab}"' in res.text


async def test_env_overrides_admin_settings_and_locks_field(
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = SystemSettingsService(uow)
    await service.update_group(SettingGroup.appearance, {"branding.title": "AdminBrand"})
    assert runtime_settings.resolve("branding.title") == ("AdminBrand", SettingSource.database)

    monkeypatch.setenv("FASTID_BRANDING_TITLE", "EnvBrand")
    assert runtime_settings.resolve("branding.title") == ("EnvBrand", SettingSource.env)
    assert runtime_settings.get_branding_title() == "EnvBrand"

    # Attempt to overwrite ENV-locked key via service should be ignored.
    updated = await service.update_group(SettingGroup.appearance, {"branding.title": "AttemptedOverwrite"})
    assert updated == 0
    assert runtime_settings.get_branding_title() == "EnvBrand"

    await _login_admin(admin_client)
    page = await admin_client.get("/admin/system-settings?tab=appearance")
    assert page.status_code == status.HTTP_200_OK
    assert "is-env-locked" in page.text
    assert "EnvBrand" in page.text


async def test_secret_settings_encrypted_and_preserved_on_blank_submit(uow: SQLAlchemyUOW) -> None:
    service = SystemSettingsService(uow)
    updated = await service.update_group(
        SettingGroup.notifications_tokens,
        {"email.smtp_password": "top-secret-smtp-value"},  # pragma: allowlist secret
    )
    assert updated == 1
    assert runtime_settings.get_str("email.smtp_password") == "top-secret-smtp-value"

    row = await uow.system_settings.find(SystemSettingKeySpecification("email.smtp_password"))
    assert row.is_secret is True
    assert row.value is not None
    assert "top-secret-smtp-value" not in row.value

    # Blank submission must keep existing secret intact.
    updated_again = await service.update_group(
        SettingGroup.notifications_tokens,
        {"email.smtp_password": ""},
    )
    assert updated_again == 0
    await service.refresh_cache()
    assert runtime_settings.get_str("email.smtp_password") == "top-secret-smtp-value"


async def test_auth_stages_enforced_in_api_and_frontend(
    client: AsyncClient,
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
) -> None:
    service = SystemSettingsService(uow)
    await service.update_group(
        SettingGroup.auth,
        {
            "auth.allow_registration": "0",
            "auth.allow_password_login": "0",
            "auth.allow_passkeys": "0",
            "auth.allow_password_recovery": "0",
        },
    )

    reg_api = await client.post(
        "/register",
        json={
            "first_name": "Blocked",
            "email": "blocked@example.com",
            "password": "StrongPassword123!",  # pragma: allowlist secret
        },
    )
    assert reg_api.status_code == status.HTTP_403_FORBIDDEN

    assert admin_settings.password is not None
    login_api = await client.post(
        "/login",
        data={
            "grant_type": "password",
            "username": admin_settings.email,
            "password": admin_settings.password,
        },
    )
    assert login_api.status_code == status.HTTP_403_FORBIDDEN

    passkey_api = await client.post("/login/passkey/options", json={})
    assert passkey_api.status_code == status.HTTP_403_FORBIDDEN

    reg_page = await admin_client.get("/register")
    assert reg_page.status_code == status.HTTP_200_OK
    assert "Registration disabled" in reg_page.text

    login_page = await admin_client.get("/login")
    assert login_page.status_code == status.HTTP_200_OK
    assert 'id="password"' not in login_page.text
    assert 'id="passkeyLoginBtn"' not in login_page.text

    restore_page = await admin_client.get("/restore", follow_redirects=False)
    assert restore_page.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert restore_page.headers["location"] == "/login"


async def test_password_policy_enforced_on_registration(client: AsyncClient, uow: SQLAlchemyUOW) -> None:
    service = SystemSettingsService(uow)
    await service.update_group(
        SettingGroup.auth,
        {
            "auth.password_min_length": "12",
            "auth.password_require_uppercase": "1",
            "auth.password_require_digit": "1",
            "auth.password_require_special": "1",
        },
    )

    weak = await client.post(
        "/register",
        json={
            "first_name": "Weak",
            "email": "weak-policy@example.com",
            "password": "short",  # pragma: allowlist secret
        },
    )
    assert weak.status_code == status.HTTP_400_BAD_REQUEST

    no_special = await client.post(
        "/register",
        json={
            "first_name": "NoSpec",
            "email": "nospec-policy@example.com",
            "password": "LongPassword123",  # pragma: allowlist secret
        },
    )
    assert no_special.status_code == status.HTTP_400_BAD_REQUEST

    strong = await client.post(
        "/register",
        json={
            "first_name": "Strong",
            "email": "strong-policy@example.com",
            "password": "LongPassword123!",  # pragma: allowlist secret
        },
    )
    assert strong.status_code == status.HTTP_201_CREATED


async def test_background_upload_serving_and_deletion_via_admin(admin_client: AsyncClient) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/system-settings?tab=appearance")
    assert page.status_code == status.HTTP_200_OK
    csrf = _extract_csrf(page.text)

    # Reject non-image payload.
    bad_upload = await admin_client.post(
        "/admin/system-settings?tab=appearance",
        data={"csrf_token": csrf, "group": "appearance", "action": "upload_bg", "zone": "auth"},
        files={"background_file": ("evil.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert bad_upload.status_code == status.HTTP_200_OK
    assert 'role="alert"' in bad_upload.text

    # Accept valid PNG upload.
    good_upload = await admin_client.post(
        "/admin/system-settings?tab=appearance",
        data={"csrf_token": csrf, "group": "appearance", "action": "upload_bg", "zone": "auth"},
        files={"background_file": ("bg.png", PNG_1X1_BYTES, "image/png")},
    )
    assert good_upload.status_code == status.HTTP_200_OK
    assert 'role="status"' in good_upload.text

    asset_res = await admin_client.get("/assets/backgrounds/auth_background")
    assert asset_res.status_code == status.HTTP_200_OK
    assert asset_res.headers["content-type"] == "image/png"
    assert asset_res.content == PNG_1X1_BYTES
    etag = asset_res.headers["etag"]

    cached_res = await admin_client.get("/assets/backgrounds/auth_background", headers={"If-None-Match": etag})
    assert cached_res.status_code == status.HTTP_304_NOT_MODIFIED

    login_page = await admin_client.get("/login")
    assert login_page.status_code == status.HTTP_200_OK
    assert "/assets/backgrounds/auth_background?v=" in login_page.text
    assert "has-custom-bg" in login_page.text

    # Delete uploaded background.
    del_res = await admin_client.post(
        "/admin/system-settings?tab=appearance",
        data={"csrf_token": csrf, "group": "appearance", "action": "delete_bg", "zone": "auth"},
    )
    assert del_res.status_code == status.HTTP_200_OK
    missing_res = await admin_client.get("/assets/backgrounds/auth_background")
    assert missing_res.status_code == status.HTTP_404_NOT_FOUND


async def test_admin_save_preset_accent_and_reset_group(admin_client: AsyncClient) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/system-settings?tab=appearance")
    csrf = _extract_csrf(page.text)

    save_res = await admin_client.post(
        "/admin/system-settings?tab=appearance",
        data={
            "csrf_token": csrf,
            "group": "appearance",
            "action": "save",
            "setting__branding.title": "AcmeID",
            "setting__appearance.accent_color": "#3b82f6",
            "setting__appearance.auth_bg_type": "preset",
            "setting__appearance.auth_bg_preset": "emerald-mist",
        },
    )
    assert save_res.status_code == status.HTTP_200_OK
    assert 'role="status"' in save_res.text

    login_page = await admin_client.get("/login")
    assert "AcmeID" in login_page.text
    assert "#3b82f6" in login_page.text
    assert "has-custom-bg" in login_page.text

    reset_res = await admin_client.post(
        "/admin/system-settings?tab=appearance",
        data={"csrf_token": csrf, "group": "appearance", "action": "reset_group"},
    )
    assert reset_res.status_code == status.HTTP_200_OK
    assert runtime_settings.get_branding_title() == "FastID"
