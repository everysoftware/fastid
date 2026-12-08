from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import yaml
from httpx import ASGITransport, AsyncClient
from starlette import status

from fastid.admin.config import admin_settings
from fastid.api.app import api_app
from fastid.auth.schemas import Contact, ContactType, UserDTO
from fastid.cache.dependencies import get_cache
from fastid.core.app import core_app
from fastid.core.lifespan import LifespanTasks
from fastid.database.dependencies import get_uow_raw
from fastid.email.client import MailClient
from fastid.email.config import EmailSettings
from fastid.email.dependencies import create_smtp_client, get_smtp
from fastid.notify.schemas import UserAction
from fastid.security.crypto import generate_otp
from fastid.settings.utils import runtime_settings
from tests import mocks
from tests.dependencies import get_test_cache, get_test_uow

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
async def real_smtp_api_client() -> AsyncIterator[AsyncClient]:
    """API client without mocking get_smtp so real SMTP dependency paths are exercised."""
    api_app.dependency_overrides[get_uow_raw] = get_test_uow
    api_app.dependency_overrides[get_cache] = get_test_cache
    transport = ASGITransport(app=api_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Content-Type": "application/json"},
    ) as client:
        yield client
    api_app.dependency_overrides = {}


@pytest.fixture
async def real_smtp_core_client() -> AsyncIterator[AsyncClient]:
    """Core client without mocking get_smtp so startup and health endpoints run unmodified."""
    core_app.dependency_overrides[get_uow_raw] = get_test_uow
    core_app.dependency_overrides[get_cache] = get_test_cache
    transport = ASGITransport(app=core_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Content-Type": "application/json"},
    ) as client:
        yield client
    core_app.dependency_overrides = {}


def test_smtp_disabled_by_default_in_settings_and_compose(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FASTID_SMTP_ENABLED", raising=False)
    settings = EmailSettings(_env_file=None)
    assert settings.smtp_enabled is False

    compose = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))
    assert "mailpit" not in compose["services"]
    assert "mailpit" not in compose["services"]["fastid-app"]["depends_on"]
    assert compose["services"]["fastid-app"]["environment"]["FASTID_SMTP_ENABLED"] == "${FASTID_SMTP_ENABLED:-false}"

    pkg_compose = yaml.safe_load((ROOT / "packaging/compose.yaml").read_text(encoding="utf-8"))
    assert "mailpit" not in pkg_compose["services"]
    assert "mailpit" not in pkg_compose["services"]["fastid-app"]["depends_on"]
    assert (
        pkg_compose["services"]["fastid-app"]["environment"]["FASTID_SMTP_ENABLED"] == "${FASTID_SMTP_ENABLED:-false}"
    )

    dev_compose = yaml.safe_load((ROOT / "compose-dev.yml").read_text(encoding="utf-8"))
    assert "mailpit" in dev_compose["services"]


async def test_startup_and_health_without_smtp(
    real_smtp_core_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_SMTP_ENABLED", "false")
    monkeypatch.setenv("FASTID_SMTP_HOST", "nonexistent.invalid")
    runtime_settings.reset()

    async with LifespanTasks(uow_factory=get_test_uow, cache_factory=get_test_cache) as tasks:
        await tasks.on_startup()

    readiness = await real_smtp_core_client.get("/readiness")
    assert readiness.status_code == status.HTTP_200_OK
    assert readiness.json() == {"status": "ok"}

    liveness = await real_smtp_core_client.get("/liveness")
    assert liveness.status_code == status.HTTP_200_OK
    assert liveness.json() == {"db": True, "cache": True}


async def test_email_client_and_dependencies_skip_connection_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_SMTP_ENABLED", "false")
    monkeypatch.setenv("FASTID_SMTP_HOST", "nonexistent.invalid")
    runtime_settings.reset()

    assert get_smtp() is None
    assert create_smtp_client() is None

    mail_client = MailClient(None, mail_from="FastID <noreply@example.com>", client_factory=create_smtp_client)
    contact = Contact(type=ContactType.email, recipient={"email": "user@example.com"})
    await mail_client.send(contact, subject="Test", content="<p>Hello</p>")


async def test_auth_and_notify_degrade_gracefully_when_smtp_disabled(
    real_smtp_api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_SMTP_ENABLED", "false")
    monkeypatch.setenv("FASTID_SMTP_HOST", "nonexistent.invalid")
    monkeypatch.setenv("FASTID_TELEGRAM_NOTIFICATION_ENABLED", "false")
    monkeypatch.setenv("FASTID_TELEGRAM_BOT_TOKEN", "")
    runtime_settings.reset()

    reg_response = await real_smtp_api_client.post("/register", json=mocks.USER_CREATE.model_dump(mode="json"))
    assert reg_response.status_code == status.HTTP_201_CREATED
    created_user = UserDTO.model_validate_json(reg_response.content)
    assert created_user.email == mocks.USER_CREATE.email

    login_response = await real_smtp_api_client.post(
        "/login",
        data={
            "grant_type": "password",
            "username": mocks.USER_CREATE.email,
            "password": mocks.USER_CREATE.password,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert login_response.status_code == status.HTTP_200_OK
    access_token = login_response.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    email_send = await real_smtp_api_client.post(
        "/email/send",
        headers=auth_headers,
        json=mocks.PUSH_NOTIFICATION_REQUEST.model_dump(mode="json"),
    )
    assert email_send.status_code == status.HTTP_400_BAD_REQUEST
    assert email_send.json()["type"] == "notification_method_disabled"

    otp_recover = await real_smtp_api_client.post(
        f"/otp/send?action={UserAction.recover_password}&email={created_user.email}",
    )
    assert otp_recover.status_code == status.HTTP_400_BAD_REQUEST
    assert otp_recover.json()["type"] == "notification_disabled"

    otp_change_password = await real_smtp_api_client.post(
        f"/otp/send?action={UserAction.change_password}",
        headers=auth_headers,
    )
    assert otp_change_password.status_code == status.HTTP_400_BAD_REQUEST
    assert otp_change_password.json()["type"] == "notification_disabled"

    otp_change_email = await real_smtp_api_client.post(
        f"/otp/send?action={UserAction.change_email}&email=new@example.com",
        headers=auth_headers,
    )
    assert otp_change_email.status_code == status.HTTP_400_BAD_REQUEST
    assert otp_change_email.json()["type"] == "notification_method_disabled"

    cache = get_test_cache()
    code = generate_otp()
    await cache.set(f"otp:users:{created_user.id}", code)
    verify_response = await real_smtp_api_client.post(
        "/otp/verify",
        headers=auth_headers,
        json={"action": UserAction.change_password, "code": code},
    )
    assert verify_response.status_code == status.HTTP_200_OK
    assert verify_response.json()["verify_token"] is not None


async def test_enabled_flag_with_blank_smtp_host_treated_as_disabled(
    real_smtp_api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_SMTP_ENABLED", "true")
    monkeypatch.setenv("FASTID_SMTP_HOST", "   ")
    monkeypatch.setenv("FASTID_TELEGRAM_NOTIFICATION_ENABLED", "false")
    monkeypatch.setenv("FASTID_TELEGRAM_BOT_TOKEN", "")
    runtime_settings.reset()

    assert runtime_settings.is_smtp_enabled() is False
    reg_response = await real_smtp_api_client.post("/register", json=mocks.USER_CREATE.model_dump(mode="json"))
    assert reg_response.status_code == status.HTTP_201_CREATED


async def test_frontend_and_admin_pages_render_without_smtp(
    admin_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTID_SMTP_ENABLED", "false")
    monkeypatch.setenv("FASTID_SMTP_HOST", "nonexistent.invalid")
    runtime_settings.reset()

    for path in ("/login", "/register", "/restore", "/privacy", "/terms"):
        page = await admin_client.get(path)
        assert page.status_code == status.HTTP_200_OK

    assert admin_settings.password is not None
    login_res = await admin_client.post(
        "/admin/login",
        data={"username": admin_settings.email, "password": admin_settings.password},
        follow_redirects=False,
    )
    assert login_res.status_code == status.HTTP_302_FOUND

    settings_page = await admin_client.get("/admin/system-settings?tab=notifications_tokens")
    assert settings_page.status_code == status.HTTP_200_OK
    assert "email.smtp_enabled" in settings_page.text
