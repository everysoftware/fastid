import pytest
from httpx import AsyncClient
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.exceptions import NoPermissionError
from fastid.auth.permissions import Requires
from fastid.auth.rbac_service import RBACService
from fastid.auth.schemas import PermissionCreate, RoleCreate, TokenResponse, UserDTO
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.jwt import jwt_backend

TEST_PASSWORD = "RbacTestPassword123!"  # noqa: S105  # pragma: allowlist secret


async def test_rbac_api_jwt_claims_introspect_and_requires(  # noqa: PLR0913, PLR0915
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    user_su: UserDTO,
    user: UserDTO,
    oauth_app: AppDTO,
    user_su_token: TokenResponse,
) -> None:
    su_headers = {"Authorization": f"Bearer {user_su_token.access_token}"}

    # Create global permission and app-scoped permission
    p_global = await client.post(
        "/rbac/permissions",
        json={"code": "billing:read", "name": "Read Billing"},
        headers=su_headers,
    )
    assert p_global.status_code == status.HTTP_201_CREATED
    global_perm_id = p_global.json()["id"]

    p_app = await client.post(
        "/rbac/permissions",
        json={"code": "docs:write", "name": "Write Docs", "app_id": str(oauth_app.id)},
        headers=su_headers,
    )
    assert p_app.status_code == status.HTTP_201_CREATED
    app_perm_id = p_app.json()["id"]

    # Create role, attach permissions, assign role to user
    role_resp = await client.post(
        "/rbac/roles",
        json={"slug": "editor", "name": "Editor"},
        headers=su_headers,
    )
    assert role_resp.status_code == status.HTTP_201_CREATED
    role_id = role_resp.json()["id"]

    r1 = await client.post(f"/rbac/roles/{role_id}/permissions/{global_perm_id}", headers=su_headers)
    assert r1.status_code == status.HTTP_204_NO_CONTENT
    r2 = await client.post(f"/rbac/roles/{role_id}/permissions/{app_perm_id}", headers=su_headers)
    assert r2.status_code == status.HTTP_204_NO_CONTENT
    r3 = await client.post(f"/rbac/users/{user.id}/roles/{role_id}", headers=su_headers)
    assert r3.status_code == status.HTTP_204_NO_CONTENT

    # Verify effective access API
    access_global = await client.get(f"/rbac/users/{user.id}/access", headers=su_headers)
    assert access_global.status_code == status.HTTP_200_OK
    assert access_global.json()["roles"] == ["editor"]
    assert access_global.json()["permissions"] == ["billing:read"]

    access_app = await client.get(
        f"/rbac/users/{user.id}/access",
        params={"app_id": str(oauth_app.id)},
        headers=su_headers,
    )
    assert access_app.status_code == status.HTTP_200_OK
    assert set(access_app.json()["permissions"]) == {"billing:read", "docs:write"}

    # Issue OAuth2 password token scoped to oauth_app -> JWT carries roles + permissions
    db_user = await uow.users.get(user.id)
    db_user.set_password(TEST_PASSWORD)
    await uow.commit()
    form_headers = {"Content-Type": "application/x-www-form-urlencoded"}
    token_resp = await client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": user.email,
            "password": TEST_PASSWORD,
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
            "scope": "openid email",
        },
        headers=form_headers,
    )
    assert token_resp.status_code == status.HTTP_200_OK, token_resp.text
    access_token = token_resp.json()["access_token"]
    payload = jwt_backend.validate_access_token(access_token, issuer="http://testserver")
    assert payload.roles == ["editor"]
    assert set(payload.permissions or []) == {"billing:read", "docs:write"}

    # Userinfo exposes roles & permissions to external client apps
    userinfo_resp = await client.get("/userinfo", headers={"Authorization": f"Bearer {access_token}"})
    assert userinfo_resp.status_code == status.HTTP_200_OK
    assert userinfo_resp.json()["roles"] == ["editor"]
    assert set(userinfo_resp.json()["permissions"]) == {"billing:read", "docs:write"}

    # RFC 7662 Token Introspection returns active=True with roles & permissions
    introspect_resp = await client.post(
        "/introspect",
        data={
            "token": access_token,
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
        },
        headers=form_headers,
    )
    assert introspect_resp.status_code == status.HTTP_200_OK
    body = introspect_resp.json()
    assert body["active"] is True
    assert body["sub"] == str(user.id)
    assert body["roles"] == ["editor"]
    assert set(body["permissions"]) == {"billing:read", "docs:write"}

    # Invalid token returns active=False
    inactive_resp = await client.post(
        "/introspect",
        data={
            "token": "invalid.jwt.token",
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
        },
        headers=form_headers,
    )
    assert inactive_resp.status_code == status.HTTP_200_OK
    assert inactive_resp.json()["active"] is False

    # Verify Requires dependency directly
    rbac = RBACService(uow)
    db_user = await uow.users.get(user.id)
    db_su = await uow.users.get(user_su.id)
    assert await Requires(permissions=["billing:read"], roles=["editor"])(db_user, rbac) == db_user
    assert await Requires(permissions=["docs:write"], app_id=oauth_app.id)(db_user, rbac) == db_user
    assert await Requires(permissions=["billing:read", "nonexistent:perm"], match_all=False)(db_user, rbac) == db_user
    with pytest.raises(NoPermissionError):
        await Requires(permissions=["billing:write"])(db_user, rbac)

    # Superuser bypasses custom permission checks
    assert await Requires(permissions=["billing:write"])(db_su, rbac) == db_su


async def test_rbac_direct_user_permission(uow: SQLAlchemyUOW, user: UserDTO) -> None:
    rbac = RBACService(uow)
    perm = await rbac.create_permission(PermissionCreate(code="reports:export", name="Export Reports"))
    role = await rbac.create_role(RoleCreate(slug="analyst", name="Analyst"))
    await rbac.assign_permission_to_user(user.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)

    access = await rbac.get_user_access(user.id)
    assert access.roles == ["analyst"]
    assert access.permissions == ["reports:export"]
