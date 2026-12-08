import re

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette import status

from fastid.admin.config import AdminSettings, admin_settings
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.core.lifespan import LifespanTasks
from fastid.database.uow import SQLAlchemyUOW
from tests.dependencies import get_test_cache, get_test_uow


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML"
    return match.group(1)


def _extract_generated_token(html: str) -> str:
    match = re.search(r'id="generated-token-value">([^<]+)</pre>', html)
    assert match is not None, "Generated token not found in HTML"
    return match.group(1).strip()


async def _login_admin(client: AsyncClient) -> None:
    assert admin_settings.password is not None
    response = await client.post(
        "/admin/login",
        data={"username": admin_settings.email, "password": admin_settings.password},
        follow_redirects=False,
    )
    assert response.status_code == status.HTTP_302_FOUND


def _active_navigation_titles(html: str) -> set[str]:
    sidebar = html.split("</aside>", 1)[0]
    links = re.findall(r'<a class="([^"]*)"[^>]*>(.*?)</a>', sidebar, re.DOTALL)
    return {
        title.group(1).strip()
        for classes, content in links
        if "nav-link" in classes.split()
        and "active" in classes.split()
        and (title := re.search(r'<span class="nav-link-title">([^<]+)</span>', content))
    }


@pytest.mark.parametrize("tab", ["register", "token", "impersonate"])
async def test_user_tools_navigation_stays_active_on_tabs_and_validation_errors(
    admin_client: AsyncClient, tab: str
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get(f"/admin/user-tools?tab={tab}")
    assert page.status_code == status.HTTP_200_OK
    assert _active_navigation_titles(page.text) == {"Entities", "User Tools"}

    invalid_form = await admin_client.post(
        f"/admin/user-tools?tab={tab}",
        data={"action": tab, "csrf_token": _extract_csrf(page.text)},
    )
    assert invalid_form.status_code == status.HTTP_200_OK
    assert 'role="alert"' in invalid_form.text
    assert _active_navigation_titles(invalid_form.text) == {"Entities", "User Tools"}


@pytest.mark.parametrize(
    ("path", "active_titles"),
    [
        ("/admin/", {"Overview"}),
        ("/admin/user/list", {"Entities", "Users"}),
        ("/admin/user/create", {"Entities", "Users"}),
    ],
)
async def test_admin_navigation_highlights_current_page(
    admin_client: AsyncClient, path: str, active_titles: set[str]
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get(path)
    assert page.status_code == status.HTTP_200_OK
    assert _active_navigation_titles(page.text) == active_titles


async def test_admin_routes_require_authentication(admin_client: AsyncClient) -> None:
    login_page = await admin_client.get("/admin/login")
    assert login_page.status_code == status.HTTP_200_OK
    assert "fastid-admin-login" in login_page.text

    for path in ("/admin/", "/admin/user-tools", "/admin/user/action/generate-token", "/admin/user/action/impersonate"):
        res = await admin_client.get(path, follow_redirects=False)
        assert res.status_code == status.HTTP_302_FOUND
        assert "/admin/login" in res.headers["location"]


async def test_admin_dashboard_and_user_create_hashes_password(
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login_admin(admin_client)

    dashboard = await admin_client.get("/admin/")
    assert dashboard.status_code == status.HTTP_200_OK
    assert "Register User" in dashboard.text
    assert "Generate User Token" in dashboard.text
    assert "Impersonate User" in dashboard.text

    create_form = await admin_client.get("/admin/user/create")
    assert create_form.status_code == status.HTTP_200_OK
    assert 'name="password"' in create_form.text
    assert 'name="hashed_password"' not in create_form.text

    create_res = await admin_client.post(
        "/admin/user/create",
        data={
            "first_name": "Alice",
            "last_name": "AdminForm",
            "email": "alice.adminform@example.com",
            "password": "PlainPassword123!",  # pragma: allowlist secret
            "is_active": "y",
            "is_verified": "y",
            "save": "Save",
        },
        follow_redirects=False,
    )
    assert create_res.status_code == status.HTTP_302_FOUND

    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.email == "alice.adminform@example.com"))).scalar_one()
        assert user.hashed_password is not None
        assert user.hashed_password != "PlainPassword123!"  # noqa: S105  # pragma: allowlist secret
        await user.verify_password("PlainPassword123!")
        original_hash = user.hashed_password
        user_id = user.id

    # Blank password on edit must preserve the existing hash.
    edit_res = await admin_client.post(
        f"/admin/user/edit/{user_id}",
        data={
            "first_name": "AliceUpdated",
            "last_name": "AdminForm",
            "email": "alice.adminform@example.com",
            "password": "",
            "is_active": "y",
            "is_verified": "y",
            "save": "Save",
        },
        follow_redirects=False,
    )
    assert edit_res.status_code == status.HTTP_302_FOUND

    async with session_factory() as session:
        refreshed = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
        assert refreshed.first_name == "AliceUpdated"
        assert refreshed.hashed_password == original_hash


async def test_user_tools_register_and_token_generation(
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login_admin(admin_client)
    custom_ttl = 900

    page = await admin_client.get("/admin/user-tools?tab=register")
    assert page.status_code == status.HTTP_200_OK
    csrf = _extract_csrf(page.text)

    bad_csrf = await admin_client.post(
        "/admin/user-tools",
        data={"action": "register", "csrf_token": "invalid"},
    )
    assert bad_csrf.status_code == status.HTTP_403_FORBIDDEN

    reg = await admin_client.post(
        "/admin/user-tools?tab=register",
        data={
            "action": "register",
            "csrf_token": csrf,
            "first_name": "Bob",
            "last_name": "Builder",
            "email": "bob.tools@example.com",
            "password": "SuperSecretPassword!9",  # pragma: allowlist secret
            "confirm_password": "SuperSecretPassword!9",  # pragma: allowlist secret
            "is_active": "on",
            "is_verified": "on",
        },
    )
    assert reg.status_code == status.HTTP_200_OK
    assert "has been registered" in reg.text

    async with session_factory() as session:
        bob = (await session.execute(select(User).where(User.email == "bob.tools@example.com"))).scalar_one()
        assert bob.is_active is True
        assert bob.is_verified is True
        assert bob.is_superuser is False
        await bob.verify_password("SuperSecretPassword!9")
        bob_id = str(bob.id)

    denied_scope = await admin_client.post(
        "/admin/user-tools?tab=token",
        data={
            "action": "token",
            "csrf_token": csrf,
            "user_id": bob_id,
            "token_type": "access",
            "scopes": ["openid", "admin"],
            "ttl_seconds": str(custom_ttl),
        },
    )
    assert denied_scope.status_code == status.HTTP_200_OK
    assert "only be granted to a superuser" in denied_scope.text

    tok_res = await admin_client.post(
        "/admin/user-tools?tab=token",
        data={
            "action": "token",
            "csrf_token": csrf,
            "user_id": bob_id,
            "token_type": "access",
            "scopes": ["openid", "email", "name"],
            "ttl_seconds": str(custom_ttl),
        },
    )
    assert tok_res.status_code == status.HTTP_200_OK
    assert tok_res.headers.get("cache-control") == "no-store"
    access_token = _extract_generated_token(tok_res.text)
    decoded = jwt.decode(access_token, options={"verify_signature": False})
    assert decoded["sub"] == bob_id
    assert decoded["exp"] - decoded["iat"] == custom_ttl

    userinfo = await admin_client.get(
        "/api/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert userinfo.status_code == status.HTTP_200_OK
    assert userinfo.json()["email"] == "bob.tools@example.com"

    id_res = await admin_client.post(
        "/admin/user-tools?tab=token",
        data={
            "action": "token",
            "csrf_token": csrf,
            "user_id": bob_id,
            "token_type": "id",
            "scopes": ["openid", "email", "name"],
            "ttl_seconds": "600",
        },
    )
    assert id_res.status_code == status.HTTP_200_OK
    id_token = _extract_generated_token(id_res.text)
    assert jwt.get_unverified_header(id_token)["alg"] == "RS256"


async def test_user_tools_impersonation_flow(
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/user-tools?tab=impersonate")
    csrf = _extract_csrf(page.text)

    target = User(
        first_name="Clara", last_name="Oswald", email="clara.tools@example.com", is_active=True, is_verified=True
    )
    inactive = User(first_name="Disabled", email="disabled.tools@example.com", is_active=False)
    await uow.users.add(target)
    await uow.users.add(inactive)
    await uow.commit()

    imp_res = await admin_client.post(
        "/admin/user-tools?tab=impersonate",
        data={
            "action": "impersonate",
            "csrf_token": csrf,
            "user_id": str(target.id),
            "next_path": "/profile",
        },
        follow_redirects=False,
    )
    assert imp_res.status_code == status.HTTP_303_SEE_OTHER
    assert imp_res.headers["location"] == "/profile"
    assert "fastidaccesstoken" in admin_client.cookies

    profile = await admin_client.get("/profile")
    assert profile.status_code == status.HTTP_200_OK
    assert "clara.tools@example.com" in profile.text

    imp_page = await admin_client.get("/admin/user-tools?tab=impersonate")
    assert imp_page.status_code == status.HTTP_200_OK
    assert "Clara Oswald" in imp_page.text

    stop_res = await admin_client.post(
        "/admin/user-tools?tab=impersonate",
        data={"action": "stop_impersonation", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert stop_res.status_code == status.HTTP_303_SEE_OTHER
    assert "fastidaccesstoken" not in admin_client.cookies
    still_admin = await admin_client.get("/admin/")
    assert still_admin.status_code == status.HTTP_200_OK

    imp_inactive = await admin_client.post(
        "/admin/user-tools?tab=impersonate",
        data={
            "action": "impersonate",
            "csrf_token": csrf,
            "user_id": str(inactive.id),
            "next_path": "/profile",
        },
    )
    assert imp_inactive.status_code == status.HTTP_200_OK
    assert "Cannot impersonate an inactive user" in imp_inactive.text


async def test_admin_without_trailing_slash_redirects() -> None:
    from httpx import ASGITransport

    from fastid.core.app import core_app

    async with AsyncClient(transport=ASGITransport(app=core_app), base_url="http://testserver") as ac:
        res = await ac.get("/admin", follow_redirects=False)
        assert res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert res.headers["location"] == "/admin/"

        res_query = await ac.get("/admin?lang=ru", follow_redirects=False)
        assert res_query.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert res_query.headers["location"] == "/admin/?lang=ru"


async def test_admin_bootstrap_skips_when_password_not_configured(
    admin_client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FASTID_ADMIN_PASSWORD", raising=False)
    assert AdminSettings(_env_file=None).password is None
    assert AdminSettings(_env_file=None, password="").password is None
    assert AdminSettings(_env_file=None, password="   ").password is None  # noqa: S106

    monkeypatch.setattr(admin_settings, "password", None)
    async with LifespanTasks(uow_factory=get_test_uow, cache_factory=get_test_cache) as tasks:
        await tasks.create_admin()
    assert await uow.users.find_or_none(EmailUserSpecification(admin_settings.email)) is None

    for candidate in ("", "admin"):
        res = await admin_client.post(
            "/admin/login",
            data={"username": admin_settings.email, "password": candidate},
            follow_redirects=False,
        )
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "session" not in res.cookies

    # When password IS explicitly set, create_admin seeds the superuser.
    monkeypatch.setattr(admin_settings, "password", "ExplicitTestAdminPass!9")
    async with LifespanTasks(uow_factory=get_test_uow, cache_factory=get_test_cache) as tasks:
        await tasks.create_admin()
    created = await uow.users.find_or_none(EmailUserSpecification(admin_settings.email))
    assert created is not None
    assert created.is_superuser is True
    assert created.is_verified is True
