from collections.abc import Iterator

import pytest
from httpx import AsyncClient
from starlette import status

from fastid.security.rate_limit import RateLimiter
from fastid.settings.utils import runtime_settings

TEST_PASSWORD = "StrongPassword123!"  # noqa: S105  # pragma: allowlist secret
WRONG_PASSWORD = "wrong-password"  # noqa: S105  # pragma: allowlist secret


@pytest.fixture
def enable_rate_limits(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("FASTID_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("FASTID_RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("FASTID_RATE_LIMIT_REGISTER_MAX", "2")
    monkeypatch.setenv("FASTID_RATE_LIMIT_LOGIN_MAX", "2")
    monkeypatch.setenv("FASTID_RATE_LIMIT_OTP_MAX", "2")
    monkeypatch.setenv("FASTID_BEHIND_PROXY", "true")
    runtime_settings.reset()
    RateLimiter.clear_memory_buckets()
    yield
    for key in (
        "FASTID_RATE_LIMIT_ENABLED",
        "FASTID_RATE_LIMIT_WINDOW_SECONDS",
        "FASTID_RATE_LIMIT_REGISTER_MAX",
        "FASTID_RATE_LIMIT_LOGIN_MAX",
        "FASTID_RATE_LIMIT_OTP_MAX",
        "FASTID_BEHIND_PROXY",
    ):
        monkeypatch.delenv(key, raising=False)
    runtime_settings.reset()
    RateLimiter.clear_memory_buckets()


async def test_register_rate_limited_per_ip_and_email(
    client: AsyncClient,
    enable_rate_limits: None,
) -> None:
    for idx in range(2):
        resp = await client.post(
            "/register",
            json={
                "first_name": "Alice",
                "last_name": "Tester",
                "email": f"rl-ip-{idx}@example.com",
                "password": TEST_PASSWORD,
            },
            headers={"X-Forwarded-For": "203.0.113.10"},
        )
        assert resp.status_code == status.HTTP_201_CREATED

    blocked_ip = await client.post(
        "/register",
        json={
            "first_name": "Alice",
            "last_name": "Tester",
            "email": "rl-ip-3@example.com",
            "password": TEST_PASSWORD,
        },
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert blocked_ip.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert "retry-after" in blocked_ip.headers
    assert blocked_ip.json()["type"] == "rate_limit_exceeded"

    # Same target email from different IPs is still blocked by per-identifier limit
    for idx in range(2):
        await client.post(
            "/register",
            json={
                "first_name": "Bob",
                "last_name": "Target",
                "email": "victim@example.com",
                "password": TEST_PASSWORD,
            },
            headers={"X-Forwarded-For": f"198.51.100.{idx + 1}"},
        )
    blocked_email = await client.post(
        "/register",
        json={
            "first_name": "Bob",
            "last_name": "Target",
            "email": "victim@example.com",
            "password": TEST_PASSWORD,
        },
        headers={"X-Forwarded-For": "198.51.100.99"},
    )
    assert blocked_email.status_code == status.HTTP_429_TOO_MANY_REQUESTS


async def test_login_rate_limited_returns_429(
    client: AsyncClient,
    enable_rate_limits: None,
) -> None:
    for _ in range(2):
        resp = await client.post(
            "/login",
            data={"grant_type": "password", "username": "nobody@example.com", "password": WRONG_PASSWORD},
            headers={"X-Forwarded-For": "203.0.113.20"},
        )
        assert resp.status_code != status.HTTP_429_TOO_MANY_REQUESTS

    blocked = await client.post(
        "/login",
        data={"grant_type": "password", "username": "nobody@example.com", "password": WRONG_PASSWORD},
        headers={"X-Forwarded-For": "203.0.113.20"},
    )
    assert blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert int(blocked.headers["retry-after"]) >= 1
