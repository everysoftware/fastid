import pytest
from starlette.requests import Request

from fastid.core.config import CoreSettings
from fastid.core.dependencies import get_server_url
from fastid.security.webhooks import generate_headers, verify_headers
from fastid.settings.constants import SETTING_DEFINITIONS_BY_KEY
from fastid.settings.utils import runtime_settings


def _make_request(headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    scope = {
        "type": "http",
        "scheme": "http",
        "server": ("127.0.0.1", 8000),
        "path": "/.well-known/openid-configuration",
        "root_path": "",
        "headers": headers or [],
    }
    return Request(scope)


async def test_runtime_public_url_overrides_request_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FASTID_PUBLIC_URL", "https://sso.example.com/")
    runtime_settings.reset()
    try:
        resolved = await get_server_url(_make_request(), CoreSettings(public_url=None))
        assert resolved == "https://sso.example.com"
    finally:
        monkeypatch.delenv("FASTID_PUBLIC_URL", raising=False)
        runtime_settings.reset()


async def test_runtime_behind_proxy_setting_controls_forwarded_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FASTID_PUBLIC_URL", raising=False)
    monkeypatch.setenv("FASTID_BEHIND_PROXY", "false")
    runtime_settings.reset()
    try:
        req = _make_request(headers=[(b"x-forwarded-host", b"proxy.example.com"), (b"x-forwarded-proto", b"https")])
        resolved = await get_server_url(req, CoreSettings(public_url=None, behind_proxy=True))
        assert resolved == "http://127.0.0.1:8000"
    finally:
        monkeypatch.delenv("FASTID_BEHIND_PROXY", raising=False)
        runtime_settings.reset()


def test_webhook_headers_and_algorithm_read_from_runtime_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FASTID_WEBHOOK_SIGNATURE_ALGORITHM", "sha512")
    monkeypatch.setenv("FASTID_WEBHOOK_SIGNATURE_HEADER", "X-Custom-Sig")
    monkeypatch.setenv("FASTID_WEBHOOK_TIMESTAMP_HEADER", "X-Custom-Ts")
    monkeypatch.setenv("FASTID_WEBHOOK_ID_HEADER", "X-Custom-Id")
    runtime_settings.reset()
    try:
        payload = {"event": "user.login"}
        headers = generate_headers(payload, 1_900_000_000, "wh-1", "test-secret")
        assert "X-Custom-Sig" in headers
        assert "X-Custom-Ts" in headers
        assert "X-Custom-Id" in headers
        assert verify_headers(payload, headers, "test-secret", tolerance_seconds=10**12)
    finally:
        for var in (
            "FASTID_WEBHOOK_SIGNATURE_ALGORITHM",
            "FASTID_WEBHOOK_SIGNATURE_HEADER",
            "FASTID_WEBHOOK_TIMESTAMP_HEADER",
            "FASTID_WEBHOOK_ID_HEADER",
        ):
            monkeypatch.delenv(var, raising=False)
        runtime_settings.reset()


def test_all_new_runtime_settings_registered() -> None:
    expected = {
        "core.public_url",
        "core.behind_proxy",
        "branding.service_name",
        "branding.admin_logo_url",
        "branding.admin_favicon_url",
        "auth.app_expires_in_seconds",
        "webhooks.signature_algorithm",
        "webhooks.signature_header",
        "webhooks.timestamp_header",
        "webhooks.id_header",
    }
    assert expected <= set(SETTING_DEFINITIONS_BY_KEY)
